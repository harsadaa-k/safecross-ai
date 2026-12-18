/*
  SafeCross AI - ESP32 warning display unit (optional hardware extension, Section 11)

  The ESP32 is a THIN OUTPUT LAYER. The laptop runs detection, tracking, risk and
  warning logic; this board only displays the command it receives. It never decides
  on its own whether a collision risk exists.

  Protocol (USB serial, 115200 baud): one JSON object per line, e.g.
    {"type":"warning","code":"CROSSING_OCCUPIED","message":"PEDESTRIAN CROSSING SLOW/STOP","priority":"HIGH","buzzer":1,"seq":7}
    {"type":"status","code":"CLEAR","message":"CROSSING CLEAR","priority":"LOW","buzzer":0,"seq":8}

  Safety behaviour:
    * Unknown codes / malformed lines are ignored (the previous state is kept).
    * On start-up and when no valid line arrives for COMM_TIMEOUT_MS, the display shows
      the neutral "SYSTEM NOT CONNECTED" state - never a green/"safe" message.
    * There is deliberately no green LED.

  Hardware (see README.md / wiring_diagram.png):
    OLED SSD1306 128x64 I2C : SDA=GPIO21, SCL=GPIO22, VCC=3V3, GND
    Buzzer (via NPN + 1k base resistor) : GPIO25
    Red LED   (220R) : GPIO26  - HIGH priority (CROSSING_OCCUPIED)
    Amber LED (220R) : GPIO27  - MEDIUM priority / uncertain / not connected
    Blue LED  (220R) : GPIO14  - monitoring (IDLE / CLEAR)

  Libraries (Arduino Library Manager): Adafruit SSD1306, Adafruit GFX, ArduinoJson (v7)
*/
#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <ArduinoJson.h>

// ---------------- configuration ----------------
#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64
#define OLED_ADDR 0x3C
#define PIN_SDA 21
#define PIN_SCL 22
#define PIN_BUZZER 25
#define PIN_LED_RED 26
#define PIN_LED_AMBER 27
#define PIN_LED_BLUE 14
#define BAUD 115200
#define COMM_TIMEOUT_MS 5000UL   // PC sends a heartbeat every ~2 s
#define MAX_LINE 220

Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, -1);
bool displayOk = false;

const char* KNOWN_CODES[] = {"IDLE", "CLEAR", "UNCERTAIN", "ADVANCE_CAUTION", "SPEED_CAUTION", "CROSSING_OCCUPIED"};
const size_t N_CODES = sizeof(KNOWN_CODES) / sizeof(KNOWN_CODES[0]);

enum Level { LVL_NOT_CONNECTED, LVL_LOW, LVL_MEDIUM, LVL_UNCERTAIN, LVL_HIGH };

struct State {
  char code[24];
  char message[64];
  Level level;
  bool buzzer;
} state;

char lineBuf[MAX_LINE + 1];
size_t lineLen = 0;
unsigned long lastValidMs = 0;
bool everConnected = false;
bool timedOut = true;

// ---------------- helpers ----------------
bool isKnownCode(const char* code) {
  for (size_t i = 0; i < N_CODES; i++) {
    if (strcmp(code, KNOWN_CODES[i]) == 0) return true;
  }
  return false;
}

Level levelFor(const char* code) {
  if (strcmp(code, "CROSSING_OCCUPIED") == 0) return LVL_HIGH;
  if (strcmp(code, "UNCERTAIN") == 0) return LVL_UNCERTAIN;
  if (strcmp(code, "ADVANCE_CAUTION") == 0 || strcmp(code, "SPEED_CAUTION") == 0) return LVL_MEDIUM;
  return LVL_LOW;  // IDLE, CLEAR
}

// Word-wrapped text in size-2 font (10 chars per line, up to 3 lines) below a header.
void drawWrapped(const char* text, int y0, uint8_t size) {
  const int charsPerLine = SCREEN_WIDTH / (6 * size);
  char word[32];
  int x = 0, y = y0, wl = 0;
  display.setTextSize(size);
  for (const char* p = text;; p++) {
    if (*p == ' ' || *p == '\0') {
      word[wl] = '\0';
      if (wl > 0) {
        if (x > 0 && x + wl > charsPerLine) { x = 0; y += 8 * size + 2; }
        display.setCursor(x * 6 * size, y);
        display.print(word);
        x += wl + 1;
      }
      wl = 0;
      if (*p == '\0') break;
    } else if (wl < (int)sizeof(word) - 1) {
      word[wl++] = *p;
    }
  }
}

void render() {
  if (!displayOk) return;
  display.clearDisplay();
  display.setTextColor(SSD1306_WHITE);
  display.setTextSize(1);
  display.setCursor(0, 0);
  if (state.level == LVL_NOT_CONNECTED) {
    display.print("SafeCross AI");
    display.drawLine(0, 10, 127, 10, SSD1306_WHITE);
    drawWrapped("SYSTEM NOT CONNECTED", 16, 2);
  } else {
    display.print(state.code);
    display.drawLine(0, 10, 127, 10, SSD1306_WHITE);
    uint8_t size = strlen(state.message) > 30 ? 1 : 2;
    drawWrapped(state.message, 14, size);
    if (state.level == LVL_HIGH) display.drawRect(0, 0, 128, 64, SSD1306_WHITE);
  }
  display.display();
}

void setNotConnected() {
  strncpy(state.code, "NOT_CONNECTED", sizeof(state.code));
  strncpy(state.message, "SYSTEM NOT CONNECTED", sizeof(state.message));
  state.level = LVL_NOT_CONNECTED;
  state.buzzer = false;
  render();
}

void applyCommand(const char* code, const char* message, bool buzzer) {
  bool changed = strcmp(code, state.code) != 0 || strcmp(message, state.message) != 0;
  strncpy(state.code, code, sizeof(state.code) - 1);
  state.code[sizeof(state.code) - 1] = '\0';
  strncpy(state.message, message, sizeof(state.message) - 1);
  state.message[sizeof(state.message) - 1] = '\0';
  state.level = levelFor(code);
  state.buzzer = buzzer && state.level == LVL_HIGH;
  if (changed) render();
}

void handleLine(char* line) {
  JsonDocument doc;
  DeserializationError err = deserializeJson(doc, line);
  if (err) { Serial.println("{\"error\":\"bad_json\"}"); return; }
  const char* type = doc["type"] | "";
  const char* code = doc["code"] | "";
  const char* message = doc["message"] | "";
  if (strcmp(type, "warning") != 0 && strcmp(type, "status") != 0) { Serial.println("{\"error\":\"bad_type\"}"); return; }
  if (!isKnownCode(code)) { Serial.println("{\"error\":\"unknown_code\"}"); return; }  // ignore safely
  if (strlen(message) == 0) { Serial.println("{\"error\":\"empty_message\"}"); return; }
  bool buzzer = (doc["buzzer"] | 0) == 1;
  lastValidMs = millis();
  everConnected = true;
  timedOut = false;
  applyCommand(code, message, buzzer);
  Serial.printf("{\"ack\":%ld,\"code\":\"%s\"}\n", (long)(doc["seq"] | 0), code);
}

void updateOutputs(unsigned long now) {
  bool blinkFast = (now / 250) % 2;
  bool blinkSlow = (now / 600) % 2;
  bool red = false, amber = false, blue = false;
  switch (state.level) {
    case LVL_HIGH: red = blinkFast; break;
    case LVL_MEDIUM: amber = true; break;
    case LVL_UNCERTAIN: amber = blinkFast; break;
    case LVL_LOW: blue = true; break;
    case LVL_NOT_CONNECTED: amber = blinkSlow; break;
  }
  digitalWrite(PIN_LED_RED, red);
  digitalWrite(PIN_LED_AMBER, amber);
  digitalWrite(PIN_LED_BLUE, blue);
  // Buzzer: 3 short beeps every 1.5 s while a HIGH warning with buzzer=1 is active.
  bool beep = false;
  if (state.buzzer) {
    unsigned long ph = now % 1500;
    beep = (ph < 120) || (ph >= 240 && ph < 360) || (ph >= 480 && ph < 600);
  }
  digitalWrite(PIN_BUZZER, beep);
}

// ---------------- Arduino entry points ----------------
void setup() {
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_LED_RED, OUTPUT);
  pinMode(PIN_LED_AMBER, OUTPUT);
  pinMode(PIN_LED_BLUE, OUTPUT);
  digitalWrite(PIN_BUZZER, LOW);
  Serial.begin(BAUD);
  Wire.begin(PIN_SDA, PIN_SCL);
  displayOk = display.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR);
  if (!displayOk) Serial.println("{\"error\":\"oled_not_found\"}");
  setNotConnected();
  Serial.println("{\"status\":\"ready\",\"device\":\"safecross-esp32\"}");
}

void loop() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      if (lineLen > 0) {
        lineBuf[lineLen] = '\0';
        handleLine(lineBuf);
        lineLen = 0;
      }
    } else if (lineLen < MAX_LINE) {
      lineBuf[lineLen++] = c;
    } else {
      lineLen = 0;  // overlong line: drop it
      Serial.println("{\"error\":\"line_too_long\"}");
    }
  }
  unsigned long now = millis();
  if (!timedOut && now - lastValidMs > COMM_TIMEOUT_MS) {
    // PC application stopped or cable pulled: never leave a stale warning or a "clear" message up.
    timedOut = true;
    setNotConnected();
  }
  updateOutputs(now);
  delay(10);
}
