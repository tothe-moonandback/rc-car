/*
  RC car controller: Arduino Uno + L298N + HC-05

  Commands (from Bluetooth, or USB Serial Monitor for testing):
    F = forward   B = backward   L = spin left   R = spin right   S = stop
    V<0-255> followed by newline = set speed, e.g. "V180\n"

  Safety: if no byte arrives for CMD_TIMEOUT_MS, the motors stop.
  The laptop app re-sends the current command every 150 ms to keep it alive,
  so if Bluetooth drops, the car stops by itself within half a second.

  Wiring:
    L298N ENA -> D5   IN1 -> D7   IN2 -> D8    (left motor)
    L298N ENB -> D6   IN3 -> D9   IN4 -> D10   (right motor)
    HC-05 TXD -> D2
    HC-05 RXD <- D3 through a divider (1k from D3, 2k to GND): HC-05 RX is 3.3 V
    Remove the ENA/ENB jumpers on the L298N. Common GND for everything.
*/

#include <SoftwareSerial.h>

// ---------------- pins (change here if you wire differently)
const uint8_t BT_RX = 2;   // Arduino receives on this pin (HC-05 TXD)
const uint8_t BT_TX = 3;   // Arduino sends on this pin (HC-05 RXD, via divider)

const uint8_t ENA = 5;     // PWM, left motor speed
const uint8_t IN1 = 7;
const uint8_t IN2 = 8;
const uint8_t ENB = 6;     // PWM, right motor speed
const uint8_t IN3 = 9;
const uint8_t IN4 = 10;

// ---------------- settings
const long BT_BAUD = 9600;               // HC-05 default
const unsigned long CMD_TIMEOUT_MS = 500;
const uint8_t DEFAULT_SPEED = 180;
const bool DEBUG = true;                 // print received commands to USB Serial

SoftwareSerial bt(BT_RX, BT_TX);

uint8_t speed = DEFAULT_SPEED;
char current = 'S';
unsigned long lastRx = 0;

// Speed parsing state for "V<digits>\n"
bool readingSpeed = false;
int speedBuf = 0;

// ---------------- motor helpers
// dir: 1 = forward, -1 = backward, 0 = stop
void setMotor(uint8_t en, uint8_t inA, uint8_t inB, int dir) {
  digitalWrite(inA, dir > 0 ? HIGH : LOW);
  digitalWrite(inB, dir < 0 ? HIGH : LOW);
  analogWrite(en, dir == 0 ? 0 : speed);
}

void drive(char cmd) {
  switch (cmd) {
    case 'F': setMotor(ENA, IN1, IN2,  1); setMotor(ENB, IN3, IN4,  1); break;
    case 'B': setMotor(ENA, IN1, IN2, -1); setMotor(ENB, IN3, IN4, -1); break;
    case 'L': setMotor(ENA, IN1, IN2, -1); setMotor(ENB, IN3, IN4,  1); break;  // spin left
    case 'R': setMotor(ENA, IN1, IN2,  1); setMotor(ENB, IN3, IN4, -1); break;  // spin right
    default:  setMotor(ENA, IN1, IN2,  0); setMotor(ENB, IN3, IN4,  0); cmd = 'S'; break;
  }
  if (DEBUG && cmd != current) {
    Serial.print(F("cmd ")); Serial.println(cmd);
  }
  current = cmd;
}

// ---------------- command parser (one byte at a time)
void handleByte(char c) {
  lastRx = millis();

  if (readingSpeed) {
    if (c >= '0' && c <= '9') {
      speedBuf = speedBuf * 10 + (c - '0');
      if (speedBuf > 255) speedBuf = 255;
      return;
    }
    // Any non-digit ends the number
    readingSpeed = false;
    speed = speedBuf;
    drive(current);                      // apply new speed right away
    if (DEBUG) { Serial.print(F("speed ")); Serial.println(speed); }
    if (c == '\n' || c == '\r') return;
  }

  switch (c) {
    case 'F': case 'B': case 'L': case 'R': case 'S':
      drive(c);
      break;
    case 'V':
      readingSpeed = true;
      speedBuf = 0;
      break;
    default:
      break;                             // ignore anything else (spaces, newlines)
  }
}

void setup() {
  pinMode(ENA, OUTPUT); pinMode(IN1, OUTPUT); pinMode(IN2, OUTPUT);
  pinMode(ENB, OUTPUT); pinMode(IN3, OUTPUT); pinMode(IN4, OUTPUT);
  drive('S');

  Serial.begin(9600);                    // USB, for debugging and Serial Monitor tests
  bt.begin(BT_BAUD);
  Serial.println(F("RC car ready"));
}

void loop() {
  while (bt.available()) handleByte(bt.read());
  while (Serial.available()) handleByte(Serial.read());   // test without Bluetooth

  // Watchdog: link went quiet while moving -> stop
  if (current != 'S' && millis() - lastRx > CMD_TIMEOUT_MS) {
    drive('S');
    if (DEBUG) Serial.println(F("timeout: stopped"));
  }
}
