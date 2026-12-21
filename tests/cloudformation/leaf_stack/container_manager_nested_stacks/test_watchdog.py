import pytest

from aws_cdk.assertions import Match

from tests.configs import (
    LEAF_MINIMAL,
    LEAF_WATCHDOG_DATAPOINTS_TO_ALARM,
    LEAF_WATCHDOG_DATAPOINTS_TO_ALARM_TOO_HIGH,
)


## Hangs off `leaf_config`, which the tests below parametrize:
@pytest.fixture
def app(cdk_app, leaf_config):
    return cdk_app(leaf_config=leaf_config)

def get_container_activity_alarm(app) -> dict:
    """ The alarm that spins the system down when nobody is connected. """
    alarms = app.container_manager_watchdog_template.find_resources(
        "AWS::CloudWatch::Alarm",
        {"Properties": {"AlarmName": Match.string_like_regexp("Container Activity")}},
    )
    assert len(alarms) == 1, "Expected exactly one Container Activity alarm."
    return list(alarms.values())[0]["Properties"]

@pytest.mark.parametrize("leaf_config", [LEAF_MINIMAL], ids=lambda config: config.label)
def test_container_activity_alarm_default(app):
    """ By default, every minute has to be below the threshold to spin down. """
    alarm = get_container_activity_alarm(app)
    assert alarm["EvaluationPeriods"] == 7
    assert "DatapointsToAlarm" not in alarm

@pytest.mark.parametrize("leaf_config", [LEAF_WATCHDOG_DATAPOINTS_TO_ALARM], ids=lambda config: config.label)
def test_container_activity_alarm_datapoints_to_alarm(app):
    """ `DatapointsToAlarm` lets some of the minutes be above the threshold. """
    alarm = get_container_activity_alarm(app)
    assert alarm["EvaluationPeriods"] == 10
    assert alarm["DatapointsToAlarm"] == 8

def test_container_activity_alarm_datapoints_too_high(cdk_app):
    """ Can't need more datapoints than there are minutes to check. """
    with pytest.raises(ValueError, match="DatapointsToAlarm"):
        cdk_app(leaf_config=LEAF_WATCHDOG_DATAPOINTS_TO_ALARM_TOO_HIGH)
