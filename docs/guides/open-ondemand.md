# Clusters with an Open OnDemand website

Many clusters have an Open OnDemand website, where you sign in with a browser, move files and open a terminal. Quachem can use that website in place of SSH. You sign in once, and the workbench on your computer submits your jobs, follows them and copies the results back.

## Set it up

1. Install the extra package: `uv tool install "quachem[portal]"`. You also need Chrome or Edge.
2. On the Targets page, choose "Slurm cluster: find the settings for me" and give the website's address, for example `https://ondemand.example.edu`, and your user name on the cluster. In a terminal: `qcw targets discover start hpc --portal https://ondemand.example.edu --user you`.
3. A browser window opens at the website. Sign in as you always do, with your second step. The window closes by itself once you are signed in.

The workbench then looks at the cluster and proposes the settings, as it does [over SSH](cluster-software.md#set-up-a-cluster-from-its-address).

Check your cluster's rules first. Some sites do not allow programs to use their website, and some turn off its terminal or its uploads, which the workbench needs.

## What the workbench does with your sign-in

- You type your password into the website itself. The workbench never sees it.
- The sign-in is kept in memory and ends when you disconnect or the workbench stops. You then sign in again. Jobs on the cluster keep running.
- The browser window has a profile of its own, so it does not have your saved passwords.
- The workbench runs its commands in the website's terminal and sends files through its Files page. It works as your user, with your permissions.
- Agents can prepare jobs, and those jobs wait for your approval. An agent's label cannot open a sign-in.

## Versions

Quachem's tests submit a job, follow it and copy its results back through Open OnDemand 3.1, 4.0, 4.1 and 4.2, installed in front of a small test cluster. No university's website has been tried yet. To try your own cluster's website:

`qcw portal check https://ondemand.example.edu`

The command signs in, runs a command, sends a small file there and back, and asks Slurm to check a job script without submitting it.

### When your cluster has a newer version

A new version often works at once. If the check passes, add the version for everyone:

1. `qcw portal check https://ondemand.example.edu --save ondemand.toml` writes a description of the version.
2. `qcw portal share ondemand.toml` shows you the file and opens GitHub with it filled in. You send it there as a pull request.

The file holds the website's page names and version number. It does not name your cluster or you, and it cannot contain code.

If the check fails because the website's pages changed, correct the page names in the saved file and run the check again with `--description ondemand.toml`. To use your corrected file before it is in a release, add `--portal-description ondemand.toml` to `qcw targets discover start`.
