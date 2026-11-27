"""Edit a copy of pruned Libxc 7.1.2 so that functional data stays in host memory and the
kernels get explicit device copies. Usage: python -I make_libxc_patch.py <libxc root>"""
import pathlib
import sys

root = pathlib.Path(sys.argv[1]) / "src"


def edit(name, pairs):
    path = root / name
    text = path.read_text(encoding="utf-8")
    for old, new, count in pairs:
        found = text.count(old)
        assert found == count, (name, old[:60], found)
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8", newline="\n")


# xc.h: device copies at the end of xc_func_type, so the layout of the existing fields
# (which GPU4PySCF declares in ctypes) does not change; and the public refresh function.
edit("xc.h", [
    ("""  double sigma_threshold;
  double tau_threshold;
};

typedef struct xc_func_type xc_func_type;
""", """  double sigma_threshold;
  double tau_threshold;

  /* Device copies of *info and *params for functionals evaluated on a GPU
     (XC_FLAGS_ON_DEVICE). The kernels read these copies; the host reads and
     writes the fields above, which are always in host memory, so it never
     touches memory that a running kernel may own. xc_func_update_device()
     refreshes the copies, and libxc calls it after initialization and after
     every change made through its own interface. */
  xc_func_info_type *info_device;
  void *params_device;
  size_t params_device_size;
  int device_id;               /* the CUDA device that holds the copies, or -1 */
};

typedef struct xc_func_type xc_func_type;
""", 1),
    ("void  xc_func_set_ext_params(xc_func_type *p, const double *ext_params);\n",
     "void  xc_func_set_ext_params(xc_func_type *p, const double *ext_params);\n"
     "/* Copy *info and *params of p and its auxiliary functionals to the current\n"
     "   device. Call it after changing p->params directly; libxc's own setters\n"
     "   call it. Does nothing for host functionals. */\n"
     "void  xc_func_update_device(xc_func_type *p);\n", 1),
])

# util.h: HIP names for the runtime calls the device copies use, and the new helpers.
edit("util.h", [
    ("#define cudaMalloc hipMalloc\n",
     "#define cudaGetDevice hipGetDevice\n#define cudaMalloc hipMalloc\n", 1),
    ("#define cudaMemcpyDefault hipMemcpyDefault\n",
     "#define cudaMemcpyDefault hipMemcpyDefault\n#define cudaMemcpyHostToDevice hipMemcpyHostToDevice\n", 1),
    ("#define cudaSuccess hipSuccess\n",
     "#define cudaSetDevice hipSetDevice\n#define cudaSuccess hipSuccess\n", 1),
    ("DLL_LOCAL void * libxc_malloc_flags(size_t size, int flags);\n",
     "DLL_LOCAL void * libxc_malloc_flags(size_t size, int flags);\n"
     "/* Size of a block from libxc_malloc_flags or libxc_calloc_flags with XC_FLAGS_ON_DEVICE */\n"
     "DLL_LOCAL size_t libxc_alloc_size(const void *ptr);\n"
     "/* Work arrays that only kernels touch: device memory with XC_FLAGS_ON_DEVICE */\n"
     "DLL_LOCAL void * libxc_device_malloc_flags(size_t size, int flags);\n"
     "DLL_LOCAL void libxc_device_free_flags(void *ptr, int flags);\n"
     "/* Make sure the device copies of p are on the current device (functionals.c) */\n"
     "DLL_LOCAL void xc_func_ensure_device(const xc_func_type *p);\n", 1),
])

# util.c: functional data in host memory with its size in front; work arrays in device memory.
util = (root / "util.c").read_text(encoding="utf-8")
start = util.index("/* choose memory managemend on gpu or cpu at runtime */")
end = util.index("void libxc_memset_flags(")
NEW_ALLOC = r'''/* choose memory managemend on gpu or cpu at runtime */

/* Functional data (info, params, ext_params, mix_coef, func_aux) is host
   memory for host and device functionals alike, so the host can read and write
   it whether or not a kernel is running. This matters on devices without
   concurrent managed access (concurrentManagedAccess == 0, for example under
   WSL2 or on Windows), where the host must not touch managed memory while any
   kernel runs. The kernels read device copies (xc_func_update_device). For a
   device functional, the size of the block is stored in front of it, so that
   params can be copied without knowing its type. */
#define LIBXC_HOST_HEADER 16

static void * host_block(size_t size, int zero){
  char *mem = zero ? (char *) calloc(1, size + LIBXC_HOST_HEADER)
                   : (char *) malloc(size + LIBXC_HOST_HEADER);
  if(mem == NULL) return NULL;
  *(size_t *) mem = size;
  return mem + LIBXC_HOST_HEADER;
}

size_t libxc_alloc_size(const void *ptr){
  return *(const size_t *) ((const char *) ptr - LIBXC_HOST_HEADER);
}

void libxc_free_flags(void *ptr, int flags){
  if ((flags & (XC_FLAGS_ON_DEVICE | XC_FLAGS_ON_HOST)) == XC_FLAGS_ON_DEVICE) {
    if(ptr != NULL) free((char *) ptr - LIBXC_HOST_HEADER);
  } else if ((flags & (XC_FLAGS_ON_DEVICE | XC_FLAGS_ON_HOST)) == XC_FLAGS_ON_HOST) {
    free(ptr);
  } else {
    fprintf(stderr, "%s:%d: in %s: neither XC_FLAGS_ON_DEVICE nor XC_FLAGS_ON_HOST is set\n", __FILE__, __LINE__, __func__);
    abort_with_backtrace();
  }
}

void* libxc_malloc_flags(size_t size, int flags){
  void* mem = NULL;
  if ((flags & (XC_FLAGS_ON_DEVICE | XC_FLAGS_ON_HOST)) == XC_FLAGS_ON_DEVICE) {
    mem = host_block(size, 0);
  } else if ((flags & (XC_FLAGS_ON_DEVICE | XC_FLAGS_ON_HOST)) == XC_FLAGS_ON_HOST) {
    mem = malloc(size);
  } else {
    fprintf(stderr, "%s:%d: in %s: neither XC_FLAGS_ON_DEVICE nor XC_FLAGS_ON_HOST is set\n", __FILE__, __LINE__, __func__);
    abort_with_backtrace();
  }
  return mem;
}


void* libxc_calloc_flags(size_t size1, size_t size2, int flags) {
  void* mem = NULL;
  if ((flags & (XC_FLAGS_ON_DEVICE | XC_FLAGS_ON_HOST)) == XC_FLAGS_ON_DEVICE) {
    mem = host_block(size1*size2, 1);
  } else if ((flags & (XC_FLAGS_ON_DEVICE | XC_FLAGS_ON_HOST)) == XC_FLAGS_ON_HOST) {
    mem = calloc(size1, size2);
  } else {
    fprintf(stderr, "%s:%d: in %s: neither XC_FLAGS_ON_DEVICE nor XC_FLAGS_ON_HOST is set\n", __FILE__, __LINE__, __func__);
    abort_with_backtrace();
  }
  return mem;
}

/* Work arrays that only kernels read and write (the buffers of xc_mix_func) */
void* libxc_device_malloc_flags(size_t size, int flags){
  void* mem = NULL;
  if ((flags & (XC_FLAGS_ON_DEVICE | XC_FLAGS_ON_HOST)) == XC_FLAGS_ON_DEVICE) {
#ifdef HAVE_CUDA
    libxc_check_device_err(cudaMalloc(&mem, size));
#else
    fprintf(stderr, "%s:%d: in %s: libxc was compiled without GPU support\n", __FILE__, __LINE__, __func__);
    abort_with_backtrace();
#endif
  } else if ((flags & (XC_FLAGS_ON_DEVICE | XC_FLAGS_ON_HOST)) == XC_FLAGS_ON_HOST) {
    mem = malloc(size);
  } else {
    fprintf(stderr, "%s:%d: in %s: neither XC_FLAGS_ON_DEVICE nor XC_FLAGS_ON_HOST is set\n", __FILE__, __LINE__, __func__);
    abort_with_backtrace();
  }
  return mem;
}

void libxc_device_free_flags(void *ptr, int flags){
  if ((flags & (XC_FLAGS_ON_DEVICE | XC_FLAGS_ON_HOST)) == XC_FLAGS_ON_DEVICE) {
#ifdef HAVE_CUDA
    libxc_check_device_ptr(ptr);
    libxc_check_device_err(cudaFree(ptr));
#else
    fprintf(stderr, "%s:%d: in %s: libxc was compiled without GPU support\n", __FILE__, __LINE__, __func__);
    abort_with_backtrace();
#endif
  } else if ((flags & (XC_FLAGS_ON_DEVICE | XC_FLAGS_ON_HOST)) == XC_FLAGS_ON_HOST) {
    free(ptr);
  } else {
    fprintf(stderr, "%s:%d: in %s: neither XC_FLAGS_ON_DEVICE nor XC_FLAGS_ON_HOST is set\n", __FILE__, __LINE__, __func__);
    abort_with_backtrace();
  }
}

'''
util = util[:start] + NEW_ALLOC + util[end:]
(root / "util.c").write_text(util, encoding="utf-8", newline="\n")

# mix_func.c: the mixing buffers are work arrays, so they are device memory.
mix = (root / "mix_func.c").read_text(encoding="utf-8")
OLD_FREE = "#define safe_free(pt, flags) if(pt != NULL) libxc_free_flags(pt, flags)"
assert mix.count(OLD_FREE) == 1
mix = mix.replace(OLD_FREE, OLD_FREE.replace("libxc_free_flags", "libxc_device_free_flags"))
cut = mix.index("xc_mgga_vars_allocate_all_flags(int family")
head, tail = mix[:cut], mix[cut:]
counts = (tail.count("libxc_malloc_flags("), tail.count("libxc_free_flags("))
assert counts == (70, 1), counts
tail = tail.replace("libxc_malloc_flags(", "libxc_device_malloc_flags(")
tail = tail.replace("libxc_free_flags(", "libxc_device_free_flags(")
(root / "mix_func.c").write_text(head + tail, encoding="utf-8", newline="\n")

# functionals.c: create, refresh and free the device copies.
DEVICE_FUNCS = r'''
#ifdef HAVE_CUDA
static void free_device_copies(xc_func_type *p)
{
  int current;
  if(p->info_device == NULL && p->params_device == NULL) return;
  libxc_check_device_err(cudaGetDevice(&current));
  if(p->device_id >= 0 && p->device_id != current)
    libxc_check_device_err(cudaSetDevice(p->device_id));
  if(p->info_device != NULL)
    libxc_check_device_err(cudaFree(p->info_device));
  if(p->params_device != NULL)
    libxc_check_device_err(cudaFree(p->params_device));
  if(p->device_id >= 0 && p->device_id != current)
    libxc_check_device_err(cudaSetDevice(current));
  p->info_device = NULL;
  p->params_device = NULL;
  p->params_device_size = 0;
  p->device_id = -1;
}
#endif

void xc_func_update_device(xc_func_type *p)
{
#ifdef HAVE_CUDA
  int ii, device;
  size_t size;

  assert(p != NULL && p->info != NULL);
  if((p->info->flags & (XC_FLAGS_ON_DEVICE | XC_FLAGS_ON_HOST)) != XC_FLAGS_ON_DEVICE)
    return;

  libxc_check_device_err(cudaGetDevice(&device));
  if(p->device_id != device)
    free_device_copies(p);

  if(p->info_device == NULL)
    libxc_check_device_err(cudaMalloc((void **) &(p->info_device), sizeof(xc_func_info_type)));
  libxc_check_device_err(cudaMemcpy(p->info_device, p->info, sizeof(xc_func_info_type),
                                    cudaMemcpyHostToDevice));

  size = (p->params != NULL) ? libxc_alloc_size(p->params) : 0;
  if(p->params_device != NULL && p->params_device_size != size){
    libxc_check_device_err(cudaFree(p->params_device));
    p->params_device = NULL;
  }
  if(size > 0){
    if(p->params_device == NULL)
      libxc_check_device_err(cudaMalloc(&(p->params_device), size));
    libxc_check_device_err(cudaMemcpy(p->params_device, p->params, size, cudaMemcpyHostToDevice));
  }
  p->params_device_size = size;
  p->device_id = device;

  for(ii=0; ii<p->n_func_aux; ii++)
    xc_func_update_device(p->func_aux[ii]);
#else
  (void) p;
#endif
}

void xc_func_ensure_device(const xc_func_type *p)
{
#ifdef HAVE_CUDA
  int device;
  libxc_check_device_err(cudaGetDevice(&device));
  if(p->device_id != device || p->info_device == NULL)
    xc_func_update_device((xc_func_type *) p);
#else
  (void) p;
#endif
}

int xc_func_init(xc_func_type *func, int functional, int nspin)
'''
edit("functionals.c", [
    ("  func->dens_threshold  = 0.0;\n  func->zeta_threshold  = 0.0;\n"
     "  func->sigma_threshold = 0.0;\n  func->tau_threshold   = 0.0;\n}\n",
     "  func->dens_threshold  = 0.0;\n  func->zeta_threshold  = 0.0;\n"
     "  func->sigma_threshold = 0.0;\n  func->tau_threshold   = 0.0;\n\n"
     "  func->info_device        = NULL;\n  func->params_device      = NULL;\n"
     "  func->params_device_size = 0;\n  func->device_id          = -1;\n}\n", 1),
    ("\nint xc_func_init(xc_func_type *func, int functional, int nspin)\n", DEVICE_FUNCS, 1),
    ("""        xc_func_end(func);
        return -1;
      }
    }
  }

  return 0;
}
""", """        xc_func_end(func);
        return -1;
      }
    }
  }

  /* the kernels read device copies of info and params */
  xc_func_update_device(func);

  return 0;
}
""", 1),
    ("""  libxc_free_flags((void *) func->info, func->info->flags);

  xc_func_nullify(func);""", """#ifdef HAVE_CUDA
  free_device_copies(func);
#endif
  libxc_free_flags((void *) func->info, func->info->flags);

  xc_func_nullify(func);""", 1),
    ("""  else if(p->info->flags & XC_FLAGS_ENFORCE_FHC)
    p->info->flags = p->info->flags ^ XC_FLAGS_ENFORCE_FHC;
}""", """  else if(p->info->flags & XC_FLAGS_ENFORCE_FHC)
    p->info->flags = p->info->flags ^ XC_FLAGS_ENFORCE_FHC;
  xc_func_update_device(p);
}""", 1),
    ("""  /* Update the parameters */
  p->info->ext_params.set(p, p->ext_params);
}""", """  /* Update the parameters */
  p->info->ext_params.set(p, p->ext_params);
  /* and their device copies, including those of the auxiliary functionals */
  xc_func_update_device(p);
}""", 1),
    ("  // we have to make a copy because the *_known_funct arrays live in\n"
     "  // host memory (libxc_malloc_flags instead returns memory than can be read\n"
     "  // from GPU and CPU).\n",
     "  // a per-instance copy, because the flags are changed per instance; it is\n"
     "  // host memory, and the kernels read the copy made by xc_func_update_device\n", 1),
])

# Work drivers: hand the kernel a copy of p whose info and params are the device copies.
for name in ("work_lda_inc.c", "work_gga_inc.c", "work_mgga_inc.c"):
    edit(name, [(
        "    libxc_check_device_err(cudaMemcpy(pgpu, p, sizeof(*pgpu), cudaMemcpyDefault));\n",
        "    xc_func_ensure_device(p);\n"
        "    xc_func_type pdevice = *p;\n"
        "    pdevice.info = p->info_device;\n"
        "    pdevice.params = p->params_device;\n"
        "    libxc_check_device_err(cudaMemcpy(pgpu, &pdevice, sizeof(*pgpu), cudaMemcpyHostToDevice));\n",
        1)])
# lda_xc_ksdt.c copies default parameters into params, which is host memory.
edit("lda_xc_ksdt.c", [("libxc_memcpy_flags(params, &par_ksdt, sizeof(lda_xc_ksdt_params), p->info->flags);",
                        "memcpy(params, &par_ksdt, sizeof(lda_xc_ksdt_params));", 1),
                       ("libxc_memcpy_flags(params, &par_gdsmfb, sizeof(lda_xc_ksdt_params), p->info->flags);",
                        "memcpy(params, &par_gdsmfb, sizeof(lda_xc_ksdt_params));", 1),
                       ("libxc_memcpy_flags(params, &par_corrksdt, sizeof(lda_xc_ksdt_params), p->info->flags);",
                        "memcpy(params, &par_corrksdt, sizeof(lda_xc_ksdt_params));", 1)])
print("ok")
