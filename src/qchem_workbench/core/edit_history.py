"""A structure's history in the 3D editor, as a job keeps it (spec section 4, "Command log"): the
structure the editor started from, as XYZ text, the command log, and the charge at each end. With
the starting structure and its charge, the edits can be repeated from the job's record:
qcw edit run start.xyz --charge <start charge> --replay edits.log.

The service keeps the history in the job's record (JobSpec.edit) and adds it to the result's
provenance when it serves or exports the result. The job bundle does not carry it, because the
engine does nothing with it, and an engine image built before the history existed refuses a
bundle field it does not know (docs/decisions.md, "A structure's command log in the job record").
"""

from pydantic import BaseModel, ConfigDict, Field

# The most characters of a structure's edit log a job input may carry, as many as the interface
# accepts for a MOL block from the sketcher.
MAX_EDIT_LOG_CHARS = 1_000_000
# The most characters of the starting structure's XYZ text: the editor's 20,000 atoms at about
# 50 characters a line.
MAX_EDIT_START_CHARS = 1_000_000


class EditHistory(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    # The editor's command log; its "# start" and "# end" lines name the content hashes of the
    # structure the edits started from and the one they ended on.
    log: str = Field(max_length=MAX_EDIT_LOG_CHARS)
    # The structure the editor started from, as XYZ text whose coordinates read back to the same
    # floats (core/molecule.py, format_xyz with exact), so the log replays on it to the same end.
    start_xyz: str = Field(max_length=MAX_EDIT_START_CHARS)
    start_charge: int
    # The charge the edits ended on. The job's own charge can differ when the researcher changed
    # the Charge field afterwards; the provenance records the job's charge in its molecule.
    end_charge: int
