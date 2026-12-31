"""The service's remote-target machinery, which the API's handlers use (api/context.py)."""

from dataclasses import dataclass

from .cluster_setup import ClusterSetupService
from .environment import EnvironmentService
from .hub import ConnectionHub
from .images import ImageProvisioner


@dataclass
class RemoteServices:
    """The connection hub, which holds every SSH session, the image provisioner, which puts
    the engine image on remote targets, and the environment service, which checks and sets up
    the cluster's own Python and PySCF on targets with runtime "cluster", and the setups of
    clusters that are not targets yet."""

    hub: ConnectionHub
    images: ImageProvisioner
    environments: EnvironmentService | None = None
    setups: ClusterSetupService | None = None
