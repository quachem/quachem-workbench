"""A structure's history in the 3D editor, as a job keeps it (spec section 4, "Command log"): the
structure the editor started from, as a molecule record with its bonds and bond orders, the
command log, and the charge at each end. With the starting structure saved as start.json and the
log as edits.log, qcw edit run start.json --replay edits.log repeats the edits.

At submission the service checks the log's "# start" and "# end" lines: the log must start on the
stored starting structure and end on the job's atoms and coordinates with the end charge
(chem/materialise.py, edit_history_problem). It does not run the commands between them.

The service keeps the history in the job's record (JobSpec.edit) and adds it to the result's
provenance when it serves or exports the result. The job bundle does not carry it, because the
engine does nothing with it, and an engine image built before the history existed refuses a
bundle field it does not know (docs/decisions.md, "A structure's command log in the job record").
"""

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .molecule import StructureRecord

# The most characters of a structure's edit log a job input may carry, as many as the interface
# accepts for a MOL block from the sketcher.
MAX_EDIT_LOG_CHARS = 1_000_000
# The most characters of a starting structure given as XYZ text, the form jobs stored before the
# record: the editor's 20,000 atoms at about 50 characters a line.
MAX_EDIT_START_CHARS = 1_000_000
# The charges an edit history may give: the bounds of the editor's own charge and of
# qcw edit run --charge.
MIN_CHARGE, MAX_CHARGE = -1000, 1000


class EditHistory(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    # The editor's command log; its "# start" and "# end" lines name the content hashes of the
    # structure the edits started from and the one they ended on.
    log: str = Field(max_length=MAX_EDIT_LOG_CHARS)
    # The structure the editor started from, with its bonds and bond orders and the editor's own
    # floats as coordinates, so the log replays on it to the same end.
    start: StructureRecord | None = None
    # The starting structure as XYZ text, which jobs submitted before the record kept instead of
    # `start`. XYZ text has no bonds, so a replay on it perceives single bonds from the distances.
    start_xyz: str | None = Field(default=None, max_length=MAX_EDIT_START_CHARS)
    start_charge: int
    # The charge the edits ended on. The job's own charge can differ when the researcher changed
    # the Charge field afterwards; the provenance records the job's charge in its molecule.
    end_charge: int

    @model_validator(mode="after")
    def _one_start(self) -> "EditHistory":
        if (self.start is None) == (self.start_xyz is None):
            raise ValueError("an edit history has exactly one of start and start_xyz")
        return self
