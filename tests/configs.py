from dataclasses import dataclass, replace
import glob
import tempfile
import yaml

from aws_cdk import (
    Duration,
    aws_ecs as ecs,
    aws_sns as sns,
)
from moto import mock_aws
from ContainerManager.utils.config_loader import load_base_config, load_leaf_config, _parse_config


# Define the dataclass for each config
@mock_aws # For describing the ec2_instance in the config loader:
@dataclass
class ConfigInfo:
    label: str
    config_input: dict
    expected_output: dict
    loader: callable

    def create_config(self):
        file_contents = yaml.safe_dump(self.config_input)
        # tempfile will create a real file, then nuke it as soon as this
        # goes out of scope:
        with tempfile.NamedTemporaryFile("w+", suffix=".yaml", delete=True) as tmp:
            tmp.write(file_contents)
            # Make sure it's written to disk
            tmp.flush()
            # Have the loader read the "fake" file:
            return self.loader(tmp.name)

    def copy(self, **changes):
        """ Return a copy of self, with `changes` applied. """
        return replace(self, **changes)

# Base and Leaf configs
BASE_MINIMAL = ConfigInfo(
    label="BaseMinimal",
    loader=load_base_config,
    config_input={
        'Domain': {
            'HostedZoneId': "Z123456789",
            'Name': "example.com",
        },
    },
    expected_output={
        'AlertSubscription': dict,
        'Domain': {
            'HostedZoneId': "Z123456789",
            'Name': "example.com",
        },
        'Vpc': {
            'MaxAZs': 1,
        },
    },
)

BASE_VPC_MAXAZS = BASE_MINIMAL.copy(
    label="BaseVpcMaxAzs",
    # Add the two dicts together:
    config_input=BASE_MINIMAL.config_input | {
        'Vpc': {
            'MaxAZs': 2,
        },
    },
    expected_output=BASE_MINIMAL.expected_output | {
        'Vpc': {
            'MaxAZs': 2,
        },
    },
)

BASE_ALERT_SUBSCRIPTION = BASE_MINIMAL.copy(
    label="BaseAlertSubscription",
    config_input=BASE_MINIMAL.config_input | {
        'AlertSubscription': {
            # Can be any whitespace-separated list of emails:
            'Email': "DoesNotExist1@gmail.com DoesNotExist2@gmail.com\nDoesNotExist3@gmail.com"
        },
    },
    expected_output=BASE_MINIMAL.expected_output | {
        'AlertSubscription': {
            sns.SubscriptionProtocol.EMAIL: [
                "DoesNotExist1@gmail.com",
                "DoesNotExist2@gmail.com",
                "DoesNotExist3@gmail.com",
            ],
        },
    },
)

BASE_ALERT_SUBSCRIPTION_NONE = BASE_MINIMAL.copy(
    label="BaseAlertSubscription",
    config_input=BASE_MINIMAL.config_input | {
        'AlertSubscription': {
            # If None, Nothing should exist in expected_output:
            'Email': None,
        },
    },
    expected_output=BASE_MINIMAL.expected_output | {
        'AlertSubscription': {},
    },
)


LEAF_MINIMAL = ConfigInfo(
    label="LeafMinimal",
    loader=load_leaf_config,
    config_input={
        "Ec2": {
            "InstanceType": "m5.large",
        },
        "Container": {
            "Image": "hello-world:latest",
            "Ports": [],
        },
        "Watchdog": {
            "Threshold": 2000,
        },
    },
    expected_output={
        'Container': {
            'Image': "hello-world:latest",
            'Ports': [],
            'Environment': {}
        },
        'Ec2': {
            'InstanceType': "m5.large",
            'MemoryInfo': {
                'SizeInMiB': int,
            },
        },
        'Watchdog': {
            'Threshold': 2000,
            'InstanceLeftUp': {
                'DurationHours': Duration,
                'ShouldStop': bool,
            },
            'MinutesWithoutConnections': Duration,
            'DatapointsToAlarm': None,
        },
        'Dashboard': {
            'Enabled': bool,
            'IntervalMinutes': Duration,
            'ShowContainerLogTimestamp': bool,
        },
        # Not declared in `config_input`, and an empty Volume means no storage at all:
        'Volume': {},
        'AlertSubscription': {},
    },
)

LEAF_EC2_CIDR_ALLOWED = LEAF_MINIMAL.copy(
    label="LeafEc2CidrAllowed",
    config_input=LEAF_MINIMAL.config_input | {
        "Ec2": LEAF_MINIMAL.config_input["Ec2"] | {
            "SshCidrAllowed": [
                "1.2.3.4/16",
            ],
            "GameCidrAllowed": [
                "5.6.7.8/32",
            ],
        },
    },
    expected_output=LEAF_MINIMAL.expected_output | {
        "Ec2": LEAF_MINIMAL.expected_output["Ec2"] | {
            "SshCidrAllowed": [
                # A /16 will simplify:
                "1.2.0.0/16",
            ],
            "GameCidrAllowed": [
                # A /32 won't change:
                "5.6.7.8/32",
            ],
        },
    },
)

LEAF_CONTAINER_PORTS = LEAF_MINIMAL.copy(
    label="LeafContainerPorts",
    # This is messy, but it's the only way to keep it in-line AND
    # auto-update if LEAF_MINIMAL changes. The only key we want
    # to update IS "Ports".
    config_input=LEAF_MINIMAL.config_input | {
        # Don't override "Image", just add "Ports":
        "Container": LEAF_MINIMAL.config_input["Container"] | {
            "Ports": [
                {"TCP": 25565},
                {"UDP": 12345},
            ],
        }
    },
    expected_output=LEAF_MINIMAL.expected_output | {
        "Container": LEAF_MINIMAL.expected_output["Container"] | {
            # Each port should translate to an ecs.PortMapping:
            "Ports": [
                ecs.PortMapping(
                    container_port=25565,
                    host_port=25565,
                    protocol=ecs.Protocol.TCP,
                ),
                ecs.PortMapping(
                    container_port=12345,
                    host_port=12345,
                    protocol=ecs.Protocol.UDP,
                ),
            ],
        }
    },
)

LEAF_CONTAINER_ENVIRONMENT = LEAF_MINIMAL.copy(
    label="LeafContainerEnvironment",
    config_input=LEAF_MINIMAL.config_input | {
        "Container": LEAF_MINIMAL.config_input["Container"] | {
            "Environment": {
                "STRING_VAR": "TRUE",
                "BOOL_VAR": True,
                "INT_VAR": 12345,
                "FLOAT_VAR": 12.345,
            },
        }
    },
    expected_output=LEAF_MINIMAL.expected_output | {
        "Container": LEAF_MINIMAL.expected_output["Container"] | {
            "Environment": {
                # Environment variables are always strings
                "STRING_VAR": "TRUE", # Make it a string if you want literal.
                "BOOL_VAR": "true", # Bools cast to all-lower.
                "INT_VAR": "12345",
                "FLOAT_VAR": "12.345",
            },
        }
    },
)

# 1: To check defaults:
LEAF_VOLUME_DEFAULT = LEAF_MINIMAL.copy(
    label="LeafVolumeDefault",
    config_input=LEAF_MINIMAL.config_input | {
        "Volume": {
            "Paths": [
                {"Path": "/data-default"},
            ],
        },
    },
    expected_output=LEAF_MINIMAL.expected_output | {
        "Volume": {
            "Paths": [
                {"Path": "/data-default/", "ReadOnly": False},
            ],
            "EnableBackups": True,
            "KeepOnDelete": True,
        },
    },
)
# 2: To check all True:
LEAF_VOLUME_ALL_TRUE = LEAF_MINIMAL.copy(
    label="LeafVolumeAllTrue",
    config_input=LEAF_MINIMAL.config_input | {
        "Volume": {
            "Paths": [
                {"Path": "/data-all-true", "ReadOnly": True},
            ],
            "EnableBackups": True,
            "KeepOnDelete": True,
        },
    },
    expected_output=LEAF_MINIMAL.expected_output | {
        "Volume": {
            "Paths": [
                {"Path": "/data-all-true/", "ReadOnly": True},
            ],
            "EnableBackups": True,
            "KeepOnDelete": True,
        },
    },
)
# 3: To check all False:
LEAF_VOLUME_ALL_FALSE = LEAF_MINIMAL.copy(
    label="LeafVolumeAllFalse",
    config_input=LEAF_MINIMAL.config_input | {
        "Volume": {
            "Paths": [
                {"Path": "/data-all-false", "ReadOnly": False},
            ],
            "EnableBackups": False,
            "KeepOnDelete": False,
        },
    },
    expected_output=LEAF_MINIMAL.expected_output | {
        "Volume": {
            "Paths": [
                {"Path": "/data-all-false/", "ReadOnly": False},
            ],
            "EnableBackups": False,
            "KeepOnDelete": False,
        },
    },
)
# 4: To check multiple paths:
LEAF_VOLUME_MULTIPLE_PATHS = LEAF_MINIMAL.copy(
    label="LeafVolumeMultiplePaths",
    config_input=LEAF_MINIMAL.config_input | {
        "Volume": {
            "Paths": [
                {"Path": "/data-1"},
                {"Path": "/config-2"},
            ],
        },
    },
    expected_output=LEAF_MINIMAL.expected_output | {
        "Volume": {
            "Paths": [
                {"Path": "/data-1/", "ReadOnly": False},
                {"Path": "/config-2/", "ReadOnly": False},
            ],
            "EnableBackups": True,
            "KeepOnDelete": True,
        },
    },
)

LEAF_MIX_CIDR_ALLOWED_PORTS = LEAF_EC2_CIDR_ALLOWED.copy(
    label="LeafMixCidrAllowedPorts",
    config_input=LEAF_EC2_CIDR_ALLOWED.config_input | {
        "Container": LEAF_CONTAINER_PORTS.config_input["Container"],
    },
    expected_output=LEAF_EC2_CIDR_ALLOWED.expected_output | {
        "Container": LEAF_CONTAINER_PORTS.expected_output["Container"],
    },
)

LEAF_WATCHDOG_DATAPOINTS_TO_ALARM = LEAF_MINIMAL.copy(
    label="LeafWatchdogDatapointsToAlarm",
    config_input=LEAF_MINIMAL.config_input | {
        "Watchdog": LEAF_MINIMAL.config_input["Watchdog"] | {
            "MinutesWithoutConnections": 10,
            "DatapointsToAlarm": 8,
        },
    },
    expected_output=LEAF_MINIMAL.expected_output | {
        "Watchdog": LEAF_MINIMAL.expected_output["Watchdog"] | {
            "DatapointsToAlarm": 8,
        },
    },
)
# DatapointsToAlarm has to be at least 1:
LEAF_WATCHDOG_DATAPOINTS_TO_ALARM_ZERO = LEAF_MINIMAL.copy(
    label="LeafWatchdogDatapointsToAlarmZero",
    config_input=LEAF_MINIMAL.config_input | {
        "Watchdog": LEAF_MINIMAL.config_input["Watchdog"] | {
            "DatapointsToAlarm": 0,
        },
    },
    expected_output=None,
)
# Parses, but can't be more than MinutesWithoutConnections (checked when the Watchdog stack is built):
LEAF_WATCHDOG_DATAPOINTS_TO_ALARM_TOO_HIGH = LEAF_MINIMAL.copy(
    label="LeafWatchdogDatapointsToAlarmTooHigh",
    config_input=LEAF_MINIMAL.config_input | {
        "Watchdog": LEAF_MINIMAL.config_input["Watchdog"] | {
            # MinutesWithoutConnections defaults to 7:
            "DatapointsToAlarm": 8,
        },
    },
    expected_output=None,
)

BASE_CONFIG_LOADED = ConfigInfo(
    label="base-stack-config.yaml",
    loader=load_base_config,
    config_input=_parse_config("./base-stack-config.yaml"),
    expected_output={}, # We don't care about the output here
)

LEAF_CONFIGS_LOADED = []
# Loop over every config in Examples (Basically `*.ya?ml`, need both extensions):
for file_path in glob.glob("./Examples/*.yaml") + glob.glob("./Examples/*.yml"):
    # _parse_config
    loaded_config = ConfigInfo(
        label=file_path.split("/")[-1],
        loader=load_leaf_config,
        config_input=_parse_config(file_path),
        expected_output={}, # We don't care about the output here
    )
    LEAF_CONFIGS_LOADED.append(loaded_config)

### CONFIGS: Collection of configs, to use in parametrize:
# Very Minimal Configs:
CONFIGS_MINIMAL = [BASE_MINIMAL, LEAF_MINIMAL]
# Configs based on real files:
CONFIGS_LOADED = [BASE_CONFIG_LOADED] + LEAF_CONFIGS_LOADED
# Configs for testing Volume logic:
LEAF_VOLUMES = [
    LEAF_VOLUME_DEFAULT,
    LEAF_VOLUME_ALL_TRUE,
    LEAF_VOLUME_ALL_FALSE,
    LEAF_VOLUME_MULTIPLE_PATHS,
]
# All valid configs:
CONFIGS_VALID = CONFIGS_MINIMAL + CONFIGS_LOADED + LEAF_VOLUMES + [
    LEAF_MIX_CIDR_ALLOWED_PORTS,
    BASE_VPC_MAXAZS,
    BASE_ALERT_SUBSCRIPTION,
    BASE_ALERT_SUBSCRIPTION_NONE,
    LEAF_EC2_CIDR_ALLOWED,
    LEAF_CONTAINER_PORTS,
    LEAF_CONTAINER_ENVIRONMENT,
    LEAF_WATCHDOG_DATAPOINTS_TO_ALARM,
]
# All invalid configs:
CONFIGS_INVALID = [
    LEAF_WATCHDOG_DATAPOINTS_TO_ALARM_ZERO,
]
