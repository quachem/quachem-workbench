CREATE USER IF NOT EXISTS 'slurm'@'%' IDENTIFIED BY 'qcw-slurmtest-only';
GRANT ALL PRIVILEGES ON slurm_acct_db.* TO 'slurm'@'%';
