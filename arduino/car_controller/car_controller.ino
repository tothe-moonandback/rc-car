/*
  RC car controller: Arduino Uno + L298N + HC-05
  Drives all wheels: every move command powers the left AND right side.

  WIRING (must match, or a side won't turn)
    LEFT wheels    L298N ENA -> D9    IN1 -> D8    IN2 -> D7     motors on OUT1 + OUT2
    RIGHT wheels   L298N ENB -> D3    IN3 -> D5    IN4 -> D4     motors on OUT3 + OUT4
    4-wheel car: both left motors share OUT1/OUT2, both right motors share OUT3/OUT4.
    HC-05 TXD -> D10. RXD on D11 is not used: the car only listens.
    Battery +  -> L298N 12V,  L298N 5V -> Arduino 5V,  all GNDs joined.

  COMMANDS (capital or small letters)
    F B L R S          forward, backward, spin left, spin right, stop
    X  Y               test: left wheels only, right wheels only
    0-9, q             speed in steps, q = full (phone app style)
    V<0-255> + newline exact speed, e.g. "V180\n"

  SAFETY: with no command for CMD_TIMEOUT_MS the motors stop.
*/
#include <SoftwareSerial.h>

// ---------------- pins: change these if your wires go somewhere else
const uint8_t BT_RX = 10, BT_TX = 11;
const uint8_t ENA = 9, IN1 = 8, IN2 = 7;     // left  (ENA must be a PWM pin)
const uint8_t ENB = 3, IN3 = 5, IN4 = 4;     // right (ENB must be a PWM pin)

// If a side turns backwards, change its false to true (or swap its motor wires)
const bool FLIP_LEFT = false;
const bool FLIP_RIGHT = false;

// ---------------- settings
const unsigned long CMD_TIMEOUT_MS = 500;
const unsigned long KICK_MS = 150;           // full power at the start of a move, so no wheel sticks

SoftwareSerial bt(BT_RX, BT_TX);

int motorSpeed = 200;
char current = 'S';
unsigned long lastCmd = 0;
unsigned long kickStart = 0;
bool kicking = false;
bool readingSpeed = false;                   // in the middle of "V180"
int speedBuf = 0;

// dir: 1 = forward, -1 = backward, 0 = stop
void setSide(uint8_t en, uint8_t a, uint8_t b, int dir, bool flip) {
  if (flip) dir = -dir;
  digitalWrite(a, dir > 0 ? HIGH : LOW);
  digitalWrite(b, dir < 0 ? HIGH : LOW);
  int power = (kicking && motorSpeed > 0) ? 255 : motorSpeed;
  analogWrite(en, dir == 0 ? 0 : power);
}

void applyMotors() {
  int left = 0, right = 0;
  switch (current) {
    case 'F': left =  1; right =  1; break;
    case 'B': left = -1; right = -1; break;
    case 'L': left = -1; right =  1; break;
    case 'R': left =  1; right = -1; break;
    case 'X': left =  1; break;
    case 'Y': right = 1; break;
  }
  setSide(ENA, IN1, IN2, left, FLIP_LEFT);
  setSide(ENB, IN3, IN4, right, FLIP_RIGHT);
}

void drive(char cmd) {
  lastCmd = millis();
  if (cmd == current) return;                // same command repeated: nothing to change
  current = cmd;
  kicking = cmd != 'S';
  kickStart = millis();
  applyMotors();
  Serial.print(F("cmd ")); Serial.println(cmd);
}

void setSpeed(int value) {
  motorSpeed = constrain(value, 0, 255);
  applyMotors();
  Serial.print(F("speed ")); Serial.println(motorSpeed);
}

void handleByte(char c) {
  bool digit = c >= '0' && c <= '9';
  if (readingSpeed) {
    if (digit) { speedBuf = min(speedBuf * 10 + (c - '0'), 255); return; }
    readingSpeed = false;                    // anything else ends the number
    setSpeed(speedBuf);
  }
  if (digit) { setSpeed((c - '0') * 255 / 10); return; }

  if (c >= 'a' && c <= 'z') c -= 'a' - 'A';
  switch (c) {
    case 'F': case 'B': case 'L': case 'R': case 'S': case 'X': case 'Y': drive(c); break;
    case 'Q': setSpeed(255); break;
    case 'V': readingSpeed = true; speedBuf = 0; break;
  }
}

void setup() {
  const uint8_t pins[] = {ENA, IN1, IN2, ENB, IN3, IN4};
  for (uint8_t p : pins) { digitalWrite(p, LOW); pinMode(p, OUTPUT); }
  Serial.begin(9600);
  bt.begin(9600);
  pinMode(BT_TX, INPUT);                     // never send: keeps 5V off the HC-05's 3.3V RXD pin
  Serial.println(F("RC car ready"));
}

void loop() {
  while (bt.available()) handleByte(bt.read());
  while (Serial.available()) handleByte(Serial.read());   // same commands over USB

  if (kicking && millis() - kickStart >= KICK_MS) { kicking = false; applyMotors(); }
  if (current != 'S' && millis() - lastCmd > CMD_TIMEOUT_MS) drive('S');
}
