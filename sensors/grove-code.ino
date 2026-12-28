#include <Wire.h>
#include <U8g2lib.h>
#include "LIS3DHTR.h"
#include "DHT20.h"

U8G2_SSD1306_128X64_NONAME_1_HW_I2C u8g2(U8G2_R0, U8X8_PIN_NONE);
LIS3DHTR<TwoWire> accel;
DHT20 dht20;

const int PIN_POT    = A0;
const int PIN_SOUND  = A2;
const int PIN_LIGHT  = A6;
const int PIN_BUTTON = 6;

float temperature = 0.0f;
float humidity    = 0.0f;
uint32_t lastDhtMs = 0;
const uint32_t DHT_INTERVAL_MS = 1500;

void formatTenths(float val, char *buf, size_t len) {
  int tenths = (int)(val * 10.0f + (val >= 0 ? 0.5f : -0.5f));
  snprintf(buf, len, "%d.%d", tenths / 10, abs(tenths % 10));
}

void drawOled(int potenciometer, int button, int light, int sound, float tempC, float humRH, float x, float y, float z) {
  char tStr[8], hStr[8], xStr[8], yStr[8], zStr[8];
  formatTenths(tempC, tStr, sizeof(tStr));
  formatTenths(humRH, hStr, sizeof(hStr));
  formatTenths(x, xStr, sizeof(xStr));
  formatTenths(y, yStr, sizeof(yStr));
  formatTenths(z, zStr, sizeof(zStr));

  char line1[32], line2[32], line3[32], line4[32];
  snprintf(line1, sizeof(line1), "B:%d P:%4d", button, potenciometer);
  snprintf(line2, sizeof(line2), "L:%4d S:%4d", light, sound);
  snprintf(line3, sizeof(line3), "T:%sC H:%s%%", tStr, hStr);
  snprintf(line4, sizeof(line4), "X:%s Y:%s Z:%s", xStr, yStr, zStr);

  u8g2.firstPage();
  do {
    u8g2.setFont(u8g2_font_6x10_tf);
    u8g2.drawStr(0, 12, line1);
    u8g2.drawStr(0, 26, line2);
    u8g2.drawStr(0, 40, line3);
    u8g2.drawStr(0, 56, line4);
  } while (u8g2.nextPage());
}

void setup() {
  Serial.begin(115200);
  while (!Serial && millis() < 3000) {}

  pinMode(PIN_BUTTON, INPUT);
  Wire.begin();
  u8g2.begin();
  dht20.begin();

  accel.begin(Wire, LIS3DHTR_ADDRESS_UPDATED);
  accel.setOutputDataRate(LIS3DHTR_DATARATE_50HZ);
  accel.setFullScaleRange(LIS3DHTR_RANGE_2G);
}

void loop() {
  uint32_t now = millis();

  int potenciometer = analogRead(PIN_POT);
  int button = digitalRead(PIN_BUTTON);
  int sound = analogRead(PIN_SOUND);
  int light = analogRead(PIN_LIGHT);

  if (lastDhtMs == 0 || (now - lastDhtMs >= DHT_INTERVAL_MS)) {
    if (dht20.read() == DHT20_OK) {
      temperature = dht20.getTemperature();
      humidity = dht20.getHumidity();
    }
    lastDhtMs = now;
  }

  float x = accel.getAccelerationX();
  float y = accel.getAccelerationY();
  float z = accel.getAccelerationZ();

  Serial.print("{\"ms\":");
  Serial.print(now);
  Serial.print(",\"potenciometer\":");
  Serial.print(potenciometer);
  Serial.print(",\"button\":");
  Serial.print(button);
  Serial.print(",\"light\":");
  Serial.print(light);
  Serial.print(",\"sound\":");
  Serial.print(sound);
  Serial.print(",\"temperature\":");
  Serial.print(temperature, 2);
  Serial.print(",\"humidity\":");
  Serial.print(humidity, 2);
  Serial.print(",\"acceleration\":{\"x\":");
  Serial.print(x, 3);
  Serial.print(",\"y\":");
  Serial.print(y, 3);
  Serial.print(",\"z\":");
  Serial.print(z, 3);
  Serial.println("}}");

  drawOled(potenciometer, button, light, sound, temperature, humidity, x, y, z);
  delay(250);
}