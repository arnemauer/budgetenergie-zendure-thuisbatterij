#pragma once

#include <cmath>
#include <cstdio>
#include <string>
#include <type_traits>

#include "esphome/components/sensor/sensor.h"
#include "esphome/components/web_server_base/web_server_base.h"
#include "esphome/core/component.h"
#include "esphome/core/log.h"

namespace esphome {
namespace homewizard_p1_emu {

static const char *const TAG = "homewizard_p1_emu";

// Compatibility trait: ESPHome >= 2026 uses request->url_to(buf), older uses request->url()
template <typename T, typename = void>
struct HasUrlBufSize : std::false_type {};

template <typename T>
struct HasUrlBufSize<T, std::void_t<decltype(T::URL_BUF_SIZE)>> : std::true_type {};

template <typename Req>
inline std::string get_req_url(Req *request) {
  if constexpr (HasUrlBufSize<Req>::value) {
    char buf[Req::URL_BUF_SIZE];
    auto ref = request->url_to(buf);
    return std::string(ref.c_str(), ref.size());
  } else {
    auto u = request->url();
    return std::string(u.c_str());
  }
}

class HomeWizardP1Emu : public Component, public AsyncWebHandler {
 public:
  explicit HomeWizardP1Emu(web_server_base::WebServerBase *base) : base_(base) {}

  void setup() override {
    this->base_->init();
    this->base_->add_handler(this);
    ESP_LOGI(TAG, "HomeWizard P1 emulator active on /api and /api/v1/data (serial=%s)",
             this->serial_.c_str());
  }

  float get_setup_priority() const override { return setup_priority::WIFI - 1.0f; }

  void set_serial(const std::string &serial) { this->serial_ = serial; }
  void set_product_name(const std::string &name) { this->product_name_ = name; }
  void set_firmware_version(const std::string &ver) { this->firmware_version_ = ver; }

  void set_active_power_sensor(sensor::Sensor *s) { this->active_power_ = s; }
  void set_active_power_l1_sensor(sensor::Sensor *s) { this->active_power_l1_ = s; }
  void set_active_power_l2_sensor(sensor::Sensor *s) { this->active_power_l2_ = s; }
  void set_active_power_l3_sensor(sensor::Sensor *s) { this->active_power_l3_ = s; }
  void set_voltage_l1_sensor(sensor::Sensor *s) { this->voltage_l1_ = s; }
  void set_voltage_l2_sensor(sensor::Sensor *s) { this->voltage_l2_ = s; }
  void set_voltage_l3_sensor(sensor::Sensor *s) { this->voltage_l3_ = s; }
  void set_current_l1_sensor(sensor::Sensor *s) { this->current_l1_ = s; }
  void set_current_l2_sensor(sensor::Sensor *s) { this->current_l2_ = s; }
  void set_current_l3_sensor(sensor::Sensor *s) { this->current_l3_ = s; }
  void set_import_total_sensor(sensor::Sensor *s) { this->import_total_ = s; }
  void set_import_t1_sensor(sensor::Sensor *s) { this->import_t1_ = s; }
  void set_import_t2_sensor(sensor::Sensor *s) { this->import_t2_ = s; }
  void set_export_total_sensor(sensor::Sensor *s) { this->export_total_ = s; }
  void set_export_t1_sensor(sensor::Sensor *s) { this->export_t1_ = s; }
  void set_export_t2_sensor(sensor::Sensor *s) { this->export_t2_ = s; }

  bool canHandle(AsyncWebServerRequest *request) const override {
    if (request->method() != HTTP_GET) {
      return false;
    }
    std::string url = get_req_url(request);
    return url == "/api" || url == "/api/v1/data" || url == "/api/v1/system";
  }

  void handleRequest(AsyncWebServerRequest *request) override {
    std::string url = get_req_url(request);

    if (url == "/api") {
      char buf[256];
      std::snprintf(
          buf, sizeof(buf),
          "{\"product_type\":\"HWE-P1\",\"product_name\":\"%s\","
          "\"serial\":\"%s\",\"firmware_version\":\"%s\",\"api_version\":\"v1\"}",
          this->product_name_.c_str(), this->serial_.c_str(),
          this->firmware_version_.c_str());
      request->send(200, "application/json", buf);
      return;
    }

    if (url == "/api/v1/system") {
      request->send(200, "application/json", "{\"cloud_enabled\":false}");
      return;
    }

    if (url == "/api/v1/data") {
      float p_total = read_or(this->active_power_, 0.0f);
      float p_l1 = this->active_power_l1_ ? read_or(this->active_power_l1_, 0.0f) : p_total;
      float p_l2 = read_or(this->active_power_l2_, 0.0f);
      float p_l3 = read_or(this->active_power_l3_, 0.0f);

      float v_l1 = read_or(this->voltage_l1_, 230.0f);
      float v_l2 = read_or(this->voltage_l2_, 0.0f);
      float v_l3 = read_or(this->voltage_l3_, 0.0f);

      float c_l1 = read_or(this->current_l1_, 0.0f);
      float c_l2 = read_or(this->current_l2_, 0.0f);
      float c_l3 = read_or(this->current_l3_, 0.0f);

      float imp_t1 = read_or(this->import_t1_, 0.0f);
      float imp_t2 = read_or(this->import_t2_, 0.0f);
      float imp_tot = this->import_total_ ? read_or(this->import_total_, 0.0f) : (imp_t1 + imp_t2);

      float exp_t1 = read_or(this->export_t1_, 0.0f);
      float exp_t2 = read_or(this->export_t2_, 0.0f);
      float exp_tot = this->export_total_ ? read_or(this->export_total_, 0.0f) : (exp_t1 + exp_t2);

      char buf[768];
      std::snprintf(
          buf, sizeof(buf),
          "{"
          "\"wifi_ssid\":\"ESPHome\","
          "\"wifi_strength\":100,"
          "\"smr_version\":50,"
          "\"meter_model\":\"ESPHome P1\","
          "\"unique_id\":\"%s\","
          "\"active_tariff\":1,"
          "\"total_power_import_kwh\":%.3f,"
          "\"total_power_import_t1_kwh\":%.3f,"
          "\"total_power_import_t2_kwh\":%.3f,"
          "\"total_power_export_kwh\":%.3f,"
          "\"total_power_export_t1_kwh\":%.3f,"
          "\"total_power_export_t2_kwh\":%.3f,"
          "\"active_power_w\":%.0f,"
          "\"active_power_l1_w\":%.0f,"
          "\"active_power_l2_w\":%.0f,"
          "\"active_power_l3_w\":%.0f,"
          "\"active_voltage_l1_v\":%.1f,"
          "\"active_voltage_l2_v\":%.1f,"
          "\"active_voltage_l3_v\":%.1f,"
          "\"active_current_l1_a\":%.2f,"
          "\"active_current_l2_a\":%.2f,"
          "\"active_current_l3_a\":%.2f"
          "}",
          this->serial_.c_str(),
          imp_tot, imp_t1, imp_t2,
          exp_tot, exp_t1, exp_t2,
          p_total, p_l1, p_l2, p_l3,
          v_l1, v_l2, v_l3,
          c_l1, c_l2, c_l3);
      request->send(200, "application/json", buf);
      return;
    }

    request->send(404, "text/plain", "Not Found");
  }

 protected:
  static float read_or(sensor::Sensor *s, float fallback) {
    if (s == nullptr || !s->has_state()) {
      return fallback;
    }
    float v = s->state;
    return std::isnan(v) ? fallback : v;
  }

  web_server_base::WebServerBase *base_;
  std::string serial_{"3c39e7aabbcc"};
  std::string product_name_{"P1 Meter"};
  std::string firmware_version_{"5.18"};

  sensor::Sensor *active_power_{nullptr};
  sensor::Sensor *active_power_l1_{nullptr};
  sensor::Sensor *active_power_l2_{nullptr};
  sensor::Sensor *active_power_l3_{nullptr};
  sensor::Sensor *voltage_l1_{nullptr};
  sensor::Sensor *voltage_l2_{nullptr};
  sensor::Sensor *voltage_l3_{nullptr};
  sensor::Sensor *current_l1_{nullptr};
  sensor::Sensor *current_l2_{nullptr};
  sensor::Sensor *current_l3_{nullptr};
  sensor::Sensor *import_total_{nullptr};
  sensor::Sensor *import_t1_{nullptr};
  sensor::Sensor *import_t2_{nullptr};
  sensor::Sensor *export_total_{nullptr};
  sensor::Sensor *export_t1_{nullptr};
  sensor::Sensor *export_t2_{nullptr};
};

}  // namespace homewizard_p1_emu
}  // namespace esphome
