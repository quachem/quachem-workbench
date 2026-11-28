# 9. Projects and approvals

## What the researcher wants to get done

A researcher wants to keep related work together and to stay in control of what software running on their behalf may compute. In the spec, a project is a named folder on disk that holds molecules, jobs, job sets and results (section 4, "Data model" and "Storage"), and jobs submitted from the command line wait for the researcher's approval in the interface when they exceed limits the researcher sets (section 4, "Use by local agents").

## Steps

Start the service and sign in, as in walkthrough 1.

1. Click Projects.

   The page says "Each project is a folder on this computer that holds its molecules, jobs and results." and, on a new installation, "No projects yet. Create one below." Below are two forms: "New project", with Name and "Folder (optional)", and "Add an existing project folder", for a folder copied from another computer or restored from a backup.

2. Type `Walkthrough demo` in Name, leave Folder empty, and click "Create the project".

   The project page opens. It shows the name, "New job in this project", "Export the project (ZIP)", the project's folder path, and two lists: "Job sets" ("A job set groups related jobs, such as isomers to rank by energy.") and "Jobs". With the folder left empty, the app created the project in `C:\Users\<you>\qchem-workbench\walkthrough-demo`.

3. Submit some jobs from the project page (walkthroughs 3 to 7 do this), then return to the project.

   The project page lists the job sets with their job counts, for example "C2H4O isomers, 3 (3 finished)" and "batch single points, 3 (2 finished)", and every job with its calculation, state, last confirmation, target and submission time. Clicking a row opens the job.

   ![A project page with its job sets and jobs](images/09-project.png)

4. Click Approvals.

   The page has two parts. "Jobs waiting for approval" lists command-line jobs that exceed the limits, with who submitted them and why each waits. "Approval limits" explains: "Jobs submitted from the command line, for example by an agent, wait here when they exceed these limits. Jobs you submit in this window never wait for approval. Software that runs as you could change these limits in the settings file, which is a documented limit." The limits are "Most jobs in one submission" (20), "Most atoms in one molecule" (50) and "Targets whose jobs always wait (comma-separated)" (empty).

5. Set "Most atoms in one molecule" to `5`, click "Save the limits", and submit a batch from the command line.

   Walkthrough 7 gives the input file and the command. The Approvals item in the left-hand list gains a badge with the number of waiting jobs, and each job appears with Approve and Reject (see the screenshot in walkthrough 7).

6. Click Approve on a row.

   The row leaves the list, and the job joins its target's queue.

7. Click Reject on a row.

   The row's buttons change to "Approve", "Reject and cancel" and "Keep". Clicking "Reject and cancel" removes the row and cancels the job; on the Jobs page it shows Cancelled.

## Where the app differs from the plan

1. **The app does not say where a new project will be created.** Settings shows "Folder for new projects" as an empty box, and the project form's Folder is optional, so the location (`C:\Users\<you>\qchem-workbench`) is visible only after the project exists. (Spec section 4, "Storage": each project is a folder on disk.) Suggestion: show the default folder as the placeholder in both fields. Fixed in 69f80bd: Settings and the project form show the default projects folder.
2. **Job and job-set pages have no way back to their project.** A job page names its target and set but not its project, and the set page links to its jobs only. Suggestion: add the project's name as a link at the top of job and set pages. Fixed in 2a98eb1: job and job set pages start with breadcrumbs that name the project as a link.
3. **The approval limits have no run-time limit.** The spec's example limits are "cluster jobs or estimated run time"; the page offers jobs per submission, atoms per molecule and targets. Atom count is a fair stand-in for cost, but the method matters as much. (Spec section 4, "Approval for compute".) Suggestion: add an estimated-cost limit once the workbench can estimate run time, and say in the page text that atoms stand in for cost until then. Partly addressed in 4def6ad: the Approvals page says that the number of atoms stands in for the cost of a job until the workbench can estimate run times; the estimated-cost limit itself waits for run-time estimates.
