// Names for the schemas of docs/api/openapi.json. schema.d.ts is generated from that file
// (npm run gen:api) and never edited by hand.
import type { components } from "./schema";

type Schemas = components["schemas"];

export type JobOut = Schemas["JobOut"];
export type ProgressOut = Schemas["ProgressOut"];
export type JobState = Schemas["JobState"];
export type HoldOut = Schemas["HoldOut"];
export type HoldCode = HoldOut["code"];
export type Task = Schemas["Task"];
export type Thermochemistry = Schemas["Thermochemistry"];
export type Citation = Schemas["Citation"];
export type ProjectOut = Schemas["ProjectOut"];
export type ProjectIn = Schemas["ProjectIn"];
export type ProjectPatch = Schemas["ProjectPatch"];
export type RegisterIn = Schemas["RegisterIn"];
export type SubmissionIn = Schemas["SubmissionIn"];
export type SubmissionOut = Schemas["SubmissionOut"];
export type SetOut = Schemas["SetOut"];
export type ComparisonOut = Schemas["ComparisonOut"];
export type IsomerGroup = Schemas["IsomerGroup"];
export type IsomerRow = Schemas["IsomerRow"];
export type SpectrumMatchIn = Schemas["SpectrumMatchIn"];
export type SpectrumMatchOut = Schemas["SpectrumMatchOut"];
export type ScaleFactorOut = Schemas["ScaleFactorOut"];
export type ScaleFactorsOut = Schemas["ScaleFactorsOut"];
export type IrAnnotations = Schemas["IrAnnotations"];
export type IrAnnotationsIn = Schemas["IrAnnotationsIn"];
export type UvVisAnnotations = Schemas["UvVisAnnotations"];
export type UvVisAnnotationsIn = Schemas["UvVisAnnotationsIn"];
export type BarrierTable = Schemas["BarrierTable"];
export type ReactionAnnotationsOut = Schemas["ReactionAnnotationsOut"];
export type ReactionAnnotationsIn = Schemas["ReactionAnnotationsIn"];
export type TsFromScanIn = Schemas["TsFromScanIn"];
export type TsOut = Schemas["TsOut"];
export type ScanOut = Schemas["ScanOut"];
export type ReactionSetIn = Schemas["ReactionSetIn"];
export type ReactionFromJobsIn = Schemas["ReactionFromJobsIn"];
export type ReactionRole = Schemas["ReactionMember"]["role"];
export type JobPage = Schemas["JobPage"];
export type SetPage = Schemas["SetPage"];
export type JobEntry = Schemas["JobEntry"];
export type SetSummaryOut = Schemas["SetSummaryOut"];
export type EntryPage = Schemas["EntryPage"];
export type ErrorOut = Schemas["ErrorOut"];
export type ResultOut = Schemas["ResultOut"];
export type ResultSummary = Schemas["ResultSummary"];
export type Result = Schemas["Result"];
export type ExcitedStates = Schemas["ExcitedStates"];
export type ExcitedState = Schemas["ExcitedState"];
export type Molecule = Schemas["Molecule"];
export type Provenance = Schemas["Provenance"];
export type ResolvedSetting = Schemas["ResolvedSetting"];
export type MoveIn = Schemas["MoveIn"];
export type TargetOut = Schemas["TargetOut"];
export type TargetConfig = Schemas["TargetConfig"];
export type TargetPatch = Schemas["TargetPatch"];
export type Settings = Schemas["Settings"];
export type SettingsPatch = Schemas["SettingsPatch"];
export type ApprovalLimits = Schemas["ApprovalLimits"];
export type ApproveIn = Schemas["ApproveIn"];
export type ScriptSwitchesOut = Schemas["ScriptSwitchesOut"];
export type NotificationSettings = Schemas["NotificationSettings"];
export type ServiceOut = Schemas["ServiceOut"];
export type HealthOut = Schemas["HealthOut"];
export type RebuildOut = Schemas["RebuildOut"];
export type NameLookupOut = Schemas["NameLookupOut"];
export type FetchedFileOut = Schemas["FetchedFileOut"];
export type NameMatch = Schemas["NameMatch"];
export type StartModeOut = Schemas["StartModeOut"];
export type StartMode = StartModeOut["mode"];
export type ArchiveLinkOut = Schemas["ArchiveLinkOut"];
export type PaperLinkOut = Schemas["PaperLinkOut"];
export type MethodOut = Schemas["MethodOut"];
export type MethodsOut = Schemas["MethodsOut"];
export type NmrShiftsMatchOut = Schemas["NmrShiftsMatchOut"];
export type NmrGroup = Schemas["GroupShift"];
export type NmrAtomShift = Schemas["AtomShift"];
export type NmrMatchOut = Schemas["MatchOut"];
export type NmrAnnotationsOut = Schemas["NmrAnnotationsOut"];
export type NmrAnnotationsIn = Schemas["NmrAnnotationsIn"];
export type NmrReferenceOut = Schemas["NmrReferenceOut"];
export type NmrSetAverage = Schemas["NmrSetAverage"];
export type NmrCandidateAverage = Schemas["CandidateAverage"];
export type NmrSetAnnotationsOut = Schemas["NmrSetAnnotationsOut"];
export type NmrSetAnnotationsIn = Schemas["NmrSetAnnotationsIn"];
export type NmrSetIn = Schemas["NmrSetIn"];
export type NmrSetSubmissionOut = Schemas["NmrSetSubmissionOut"];
export type PrepareIn = Schemas["PrepareIn"];
export type CheckOut = Schemas["CheckOut"];
export type BasisListOut = Schemas["BasisListOut"];
export type BasisCheckOut = Schemas["BasisCheckOut"];
export type BasisOut = Schemas["BasisOut"];
export type DefaultOut = Schemas["DefaultOut"];
export type SmilesProblemOut = Schemas["SmilesProblemOut"];
export type DepictIn = Schemas["DepictIn"];
export type DepictOut = Schemas["DepictOut"];
export type PreparedOut = Schemas["PreparedOut"];
export type EditorSessionIn = Schemas["EditorSessionIn"];
export type EditorStateOut = Schemas["EditorStateOut"];
export type StructureRecord = Schemas["StructureRecord"];
export type FragmentOut = Schemas["FragmentOut"];
export type ConnectionOut = Schemas["ConnectionOut"];
export type AuthPromptOut = Schemas["AuthPromptOut"];
export type AuthAnswerIn = Schemas["AuthAnswerIn"];
export type AutomationKeyIn = Schemas["AutomationKeyIn"];
export type AutomationSetupOut = Schemas["AutomationSetupOut"];
export type ImageBuildIn = Schemas["ImageBuildIn"];
export type ImageStateOut = Schemas["ImageStateOut"];
export type EnvironmentOut = Schemas["EnvironmentOut"];
export type ClusterSetupIn = Schemas["ClusterSetupIn"];
export type ClusterSetupOut = Schemas["ClusterSetupOut"];
export type ClusterSettings = Schemas["ClusterSettings"];
export type ClusterTestIn = Schemas["ClusterTestIn"];
export type ClusterTestOut = Schemas["ClusterTestOut"];
export type ClusterTestScriptOut = Schemas["ClusterTestScriptOut"];
export type SetupProposalOut = Schemas["SetupProposalOut"];
export type SettingOut = Schemas["SettingOut"];
export type EnvironmentSetupOut = Schemas["EnvironmentSetupOut"];
export type JobScriptOut = Schemas["JobScriptOut"];
export type EngineEnvironment = Schemas["EngineEnvironment"];
export type RemoteConfig = Schemas["RemoteConfig"];
export type SlurmConfig = Schemas["SlurmConfig"];
export type UnvalidatedCapability = Schemas["UnvalidatedCapability"];
export type UnvalidatedCheckIn = Schemas["UnvalidatedCheckIn"];
export type UnvalidatedCheckOut = Schemas["UnvalidatedCheckOut"];
export type ScriptSummaryOut = Schemas["ScriptSummaryOut"];
export type ScriptOut = Schemas["ScriptOut"];
export type ScriptInput = Schemas["ScriptInput"];
export type ScriptFilesOut = Schemas["ScriptFilesOut"];
export type OutputFileOut = Schemas["OutputFileOut"];
export type ScriptTemplateOut = Schemas["ScriptTemplateOut"];
export type ScriptResultOut = Schemas["ScriptResultOut"];
export type ScriptResult = Schemas["ScriptResult"];
export type ScriptProvenance = Schemas["ScriptProvenance"];
export type ScriptFailure = Schemas["ScriptFailure"];
export type Reported = Schemas["Reported"];
export type ReportedEnergy = Schemas["ReportedEnergy"];
export type ReportedStructure = Schemas["ReportedStructure"];
export type ReportedValue = Schemas["ReportedValue"];
export type QmmmResultOut = Schemas["QmmmResultOut"];
export type QmmmResult = Schemas["QmmmResult"];
export type QmmmEnergies = Schemas["QmmmEnergies"];
export type PreparationResultOut = Schemas["PreparationResultOut"];
export type PreparationResult = Schemas["PreparationResult"];
export type ProteinSystem = Schemas["ProteinSystem"];
export type QmmmSetup = Schemas["QmmmSetup"];
export type QmmmCheckIn = Schemas["QmmmCheckIn"];
export type QmmmCheckOut = Schemas["QmmmCheckOut"];
export type QmmmComparison = Schemas["QmmmComparison"];
export type PeriodicResultOut = Schemas["PeriodicResultOut"];
export type PeriodicResult = Schemas["PeriodicResult"];
export type PeriodicStructure = Schemas["PeriodicStructure"];
export type PeriodicSummaryOut = Schemas["PeriodicSummaryOut"];
export type PeriodicCheckIn = Schemas["PeriodicCheckIn"];
export type PeriodicCheckOut = Schemas["PeriodicCheckOut"];
export type PeriodicComparison = Schemas["PeriodicComparison"];
export type EquationOfState = Schemas["EquationOfState"];
export type ElasticConstants = Schemas["ElasticConstants"];
export type MagneticOrders = Schemas["MagneticOrders"];
export type BandEdges = Schemas["BandEdges"];
export type BandPath = Schemas["BandPath"];
export type Dos = Schemas["Dos"];

/** The schemas the interface relies on; contract.test.ts checks that the document has each. */
export const REQUIRED_SCHEMAS = [
  "JobOut", "ProgressOut", "JobState", "HoldOut", "Task", "Thermochemistry", "Citation", "PasswordIn", "ProjectOut", "ProjectIn", "ProjectPatch", "RegisterIn", "SubmissionIn",
  "SubmissionOut", "SetOut", "ResultOut", "ScaleFactorsOut", "ScaleFactorOut", "IrAnnotations", "IrAnnotationsIn", "UvVisAnnotations", "UvVisAnnotationsIn", "ResultSummary", "Result", "Molecule", "Provenance",
  "ResolvedSetting", "MoveIn", "TargetOut", "TargetConfig", "TargetPatch", "Settings",
  "SettingsPatch", "ApprovalLimits", "NotificationSettings", "ServiceOut", "HealthOut",
  "RebuildOut", "JobPage", "SetPage", "ErrorOut", "MethodsOut", "BasisListOut", "BasisCheckIn", "BasisCheckOut", "DefaultOut", "PrepareIn", "PreparedOut", "EditorSessionIn", "EditorStateOut", "StructureRecord", "CheckOut", "DepictIn", "DepictOut", "FragmentOut", "NameLookupOut", "NameMatch", "FetchedFileOut", "StartModeOut", "ArchiveLinkOut", "PaperLinkOut",
  "ConnectionOut", "AuthPromptOut", "AuthAnswerIn", "AutomationKeyIn", "AutomationSetupOut", "ImageBuildIn",
  "ImageStateOut", "RemoteConfig", "SlurmConfig", "TargetMessage", "ProjectMessage", "UnvalidatedCapability",
  "UnvalidatedCheckIn", "UnvalidatedCheckOut", "ScriptSummaryOut", "ScriptOut", "ScriptInput", "ScriptFilesOut",
  "OutputFileOut", "ScriptTemplateOut", "ScriptResultOut", "ScriptResult", "ScriptProvenance", "ScriptFailure", "Reported",
  "ReportedEnergy", "ReportedStructure", "ReportedValue", "EnvironmentOut", "EnvironmentSetupOut", "JobScriptOut",
  "EngineEnvironment", "QmmmResultOut", "QmmmResult", "QmmmEnergies", "PreparationResultOut", "PreparationResult",
  "ProteinSystem", "QmmmSetup", "QmmmCheckIn", "QmmmCheckOut", "QmmmComparison",
  "PeriodicResultOut", "PeriodicResult", "PeriodicStructure", "PeriodicSummaryOut", "PeriodicCheckIn", "PeriodicCheckOut",
  "PeriodicComparison", "EquationOfState", "ElasticConstants", "MagneticOrders", "Magnetism", "BandEdges", "BandPath", "Dos",
  "EngineEnvironment", "NmrShiftsMatchOut", "GroupShift", "AtomShift", "MatchOut", "NmrAnnotationsOut", "NmrAnnotationsIn",
  "NmrReferenceOut", "NmrSetAverage", "CandidateAverage", "NmrSetAnnotationsOut", "NmrSetAnnotationsIn", "NmrSetIn",
  "NmrSetSubmissionOut", "ClusterSetupIn", "ClusterSetupOut", "ClusterSettings", "ClusterTestIn", "ClusterTestOut", "ClusterTestScriptOut", "SetupProposalOut", "SettingOut", "ClusterSetupMessage",
] as const;
