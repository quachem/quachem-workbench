# 11. Settings

## What the researcher wants to get done

A researcher wants to set the app up the way they work: a light or dark look, where projects go, whether molecule names may be sent to PubChem, when to be notified, how the service starts, and which third-party software the app contains. The spec asks for a setting that turns name lookup off (section 4, "Molecule name lookup"), desktop notifications and optional email (section 4, "Scheduling"), and a licence list for the bundled software (section 8). Plan 4c adds light and dark themes and four accent colours.

## Steps

Start the service and sign in, as in walkthrough 1.

1. Click Settings (or type `g` then `s`).

   The page has five panels: the general settings, Appearance, "The workbench service", "Search index" and "Third-party software".

2. Read the general settings.

   They are "Engine image" (`qcw-engine:X.Y.Z`, where X.Y.Z is the installed release), "Folder for new projects" (empty), "Molecule name lookup" with the box "Look molecule names up in PubChem", "Notifications" with "Desktop notifications", five events ("A job finished", "A job failed", "A job was cancelled", "A job set ended", "A job waits for approval") and "Email as well", a line about the service port ("Service port 54722: change it with qcw settings set; a new port applies when the service restarts.") and "Save the settings".

3. Type a folder path in "Folder for new projects" and click "Save the settings".

   "Saved." appears beside the button, and `uv run qcw settings show` then prints the folder as "projects root". New projects created without a folder of their own use it.

4. Under Appearance, click Dark and then Violet.

   The whole window changes to the dark theme with violet highlights at once, and the text says "Changes apply at once and are kept in this browser."
   ![Settings in the dark theme with the violet accent](images/11-appearance-dark.png)

5. Untick "Look molecule names up in PubChem" and click "Save the settings".

   The text under the box changes from "On: when you choose Look up in PubChem on the new-job form, the name you typed is sent to PubChem (NCBI, the US National Library of Medicine) over HTTPS. Nothing else is sent: no SMILES string, sketch, structure file, project name or job ID..." to "Off: no molecule name is sent to PubChem, and the lookup on the new-job form is unavailable."

6. Open New job and look under "Look up a name".

   The notice now reads "Name lookup is turned off, so no name is sent to PubChem. Turn name lookup on in Settings."

   ![The New job form with name lookup turned off](images/11-lookup-off.png)

7. Back in Settings, read the notification settings.

   "Desktop notifications" sends a Windows notification for each ticked event. During this recording, desktop notifications were turned off with `uv run qcw settings set --desktop off`, so the service panel reads "notifications are off" while the five event boxes stay ticked. Leave desktop notifications off while you test, because every finished stub job would otherwise raise one.

8. Read "The workbench service" panel.

   It shows Sleep ("sleep is allowed: no job is queued or running", or, while jobs are queued, "the computer is kept awake (SetThreadExecutionState)"), Notifications, the Address, and "Start the workbench service" with three choices: "When needed", "When I log in" and "When the computer starts", each explained, and an Apply button. This recording left the choice at "When needed".

9. Read "Search index".

   "The search index is rebuilt from the project folders; rebuilding loses no data." with a "Rebuild the index" button.

10. Read "Third-party software".

    The panel says the workbench is open source (Apache-2.0) and ships 385 third-party packages under permissive licences. It names the one exception, the InChI library 1.06 inside the 2D sketcher, with its licence and its source, and offers "The full licence text of InChI 1.06" and "All 385 packages and their licences". Under "Typefaces and copied source" it lists Inter 4.1 and JetBrains Mono 2.304 (both SIL Open Font License 1.1) and the copied shadcn/ui component source (MIT), each with a link to its release and an entry for its licence text.

## Where the app differs from the plan

1. **The event boxes stay active while notifications are off.** With desktop notifications off and email off, the five "Notify me when" boxes still show ticked and can be changed, so it is unclear whether anything will be sent. (Spec section 4, "Scheduling": desktop notifications, and optional email.) Suggestion: grey out the events while no notification route is on. Fixed in 868d80d: the event boxes are disabled while no notification route is on.
2. **The service port can be changed only on the command line.** Settings shows the port with "change it with qcw settings set". (Spec section 4: the command line covers every operation of the interface; here the reverse gap shows a researcher a command instead of a control.) Suggestion: add a port field that applies on the next restart, or keep the note and add the full command to copy. Fixed in 868d80d: Settings has a port field, and a changed port applies when the workbench service restarts.
3. **The sleep line shows a Windows function name.** "the computer is kept awake (SetThreadExecutionState)" is program detail. Suggestion: write "the computer is kept awake while jobs are queued or running". Fixed in 868d80d: the line says in plain words that idle sleep is held off while jobs are queued or running.
4. **"Folder for new projects" is empty by default.** The box does not show the folder that new projects actually use (walkthrough 9, difference 1). Fixed in 69f80bd: the box shows the default projects folder.
5. **Not performed: start at login and at boot.** Changing "Start the workbench service" writes a Windows login entry or a boot task, so this recording did not apply it (walkthrough 1, difference 6).
