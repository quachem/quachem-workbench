"""The service's remote-target machinery, which the API's handlers use (api/context.py)."""

from dataclasses import dataclass

from .hub import ConnectionHub
from .images import ImageProvisioner


@dataclass
class RemoteServices:
    """The connection hub, which holds every SSH session, and the image provisioner, which
    puts the engine image on remote targets."""

    hub: ConnectionHub
    images: ImageProvisioner
