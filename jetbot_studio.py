"""Start the paired Studio service on a provisioned JetBot."""
from jetbot_nstru.app.core import run
from jetbot_nstru.app.studio import PANELS
from jetbot_nstru.studio import RobotDiscovery

if __name__ == "__main__":
    run(PANELS, "JetBot Studio", discovery=RobotDiscovery())
