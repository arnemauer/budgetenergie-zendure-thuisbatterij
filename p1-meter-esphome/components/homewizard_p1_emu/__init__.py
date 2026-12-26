import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.components import sensor, web_server_base
from esphome.components.web_server_base import CONF_WEB_SERVER_BASE_ID
from esphome.const import CONF_ID

CODEOWNERS = ["@local"]
DEPENDENCIES = ["network"]
AUTO_LOAD = ["web_server_base"]

CONF_SERIAL = "serial"
CONF_PRODUCT_NAME = "product_name"
CONF_FIRMWARE_VERSION = "firmware_version"
CONF_ACTIVE_POWER = "active_power"
CONF_ACTIVE_POWER_L1 = "active_power_l1"
CONF_ACTIVE_POWER_L2 = "active_power_l2"
CONF_ACTIVE_POWER_L3 = "active_power_l3"
CONF_VOLTAGE_L1 = "voltage_l1"
CONF_VOLTAGE_L2 = "voltage_l2"
CONF_VOLTAGE_L3 = "voltage_l3"
CONF_CURRENT_L1 = "current_l1"
CONF_CURRENT_L2 = "current_l2"
CONF_CURRENT_L3 = "current_l3"
CONF_IMPORT_TOTAL = "total_power_import"
CONF_IMPORT_T1 = "total_power_import_t1"
CONF_IMPORT_T2 = "total_power_import_t2"
CONF_EXPORT_TOTAL = "total_power_export"
CONF_EXPORT_T1 = "total_power_export_t1"
CONF_EXPORT_T2 = "total_power_export_t2"

homewizard_p1_emu_ns = cg.esphome_ns.namespace("homewizard_p1_emu")
HomeWizardP1Emu = homewizard_p1_emu_ns.class_(
    "HomeWizardP1Emu", cg.Component
)

CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(): cv.declare_id(HomeWizardP1Emu),
        cv.GenerateID(CONF_WEB_SERVER_BASE_ID): cv.use_id(
            web_server_base.WebServerBase
        ),
        cv.Optional(CONF_SERIAL, default="3c39e7aabbcc"): cv.string,
        cv.Optional(CONF_PRODUCT_NAME, default="P1 Meter"): cv.string,
        cv.Optional(CONF_FIRMWARE_VERSION, default="5.18"): cv.string,
        cv.Required(CONF_ACTIVE_POWER): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_ACTIVE_POWER_L1): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_ACTIVE_POWER_L2): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_ACTIVE_POWER_L3): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_VOLTAGE_L1): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_VOLTAGE_L2): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_VOLTAGE_L3): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_CURRENT_L1): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_CURRENT_L2): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_CURRENT_L3): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_IMPORT_TOTAL): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_IMPORT_T1): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_IMPORT_T2): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_EXPORT_TOTAL): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_EXPORT_T1): cv.use_id(sensor.Sensor),
        cv.Optional(CONF_EXPORT_T2): cv.use_id(sensor.Sensor),
    }
).extend(cv.COMPONENT_SCHEMA)


async def to_code(config):
    base = await cg.get_variable(config[CONF_WEB_SERVER_BASE_ID])
    var = cg.new_Pvariable(config[CONF_ID], base)
    await cg.register_component(var, config)

    cg.add(var.set_serial(config[CONF_SERIAL]))
    cg.add(var.set_product_name(config[CONF_PRODUCT_NAME]))
    cg.add(var.set_firmware_version(config[CONF_FIRMWARE_VERSION]))

    sensor_setters = [
        (CONF_ACTIVE_POWER, "set_active_power_sensor"),
        (CONF_ACTIVE_POWER_L1, "set_active_power_l1_sensor"),
        (CONF_ACTIVE_POWER_L2, "set_active_power_l2_sensor"),
        (CONF_ACTIVE_POWER_L3, "set_active_power_l3_sensor"),
        (CONF_VOLTAGE_L1, "set_voltage_l1_sensor"),
        (CONF_VOLTAGE_L2, "set_voltage_l2_sensor"),
        (CONF_VOLTAGE_L3, "set_voltage_l3_sensor"),
        (CONF_CURRENT_L1, "set_current_l1_sensor"),
        (CONF_CURRENT_L2, "set_current_l2_sensor"),
        (CONF_CURRENT_L3, "set_current_l3_sensor"),
        (CONF_IMPORT_TOTAL, "set_import_total_sensor"),
        (CONF_IMPORT_T1, "set_import_t1_sensor"),
        (CONF_IMPORT_T2, "set_import_t2_sensor"),
        (CONF_EXPORT_TOTAL, "set_export_total_sensor"),
        (CONF_EXPORT_T1, "set_export_t1_sensor"),
        (CONF_EXPORT_T2, "set_export_t2_sensor"),
    ]

    for key, setter in sensor_setters:
        if key in config:
            sens = await cg.get_variable(config[key])
            cg.add(getattr(var, setter)(sens))
