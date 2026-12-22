/*
  Motor and power test. No Bluetooth, no laptop: upload it, unplug USB, run on battery.
  Repeats forever at full speed:
    1 blink  -> LEFT side forward for 2 s   (OUT1/OUT2)
    2 blinks -> RIGHT side forward for 2 s  (OUT3/OUT4)
    3 blinks -> BOTH sides forward for 2 s
  Blinks are on the Uno's built-in "L" LED. Same pins as car_controller.ino.
  When you're done, upload car_controller.ino again.
*/
const uint8_t ENA = 9, IN1 = 8, IN2 = 7;    // left
const uint8_t ENB = 3, IN3 = 5, IN4 = 4;    // right

void sides(bool left, bool right) {
  digitalWrite(IN1, left);  digitalWrite(IN2, LOW); digitalWrite(ENA, left);
  digitalWrite(IN3, right); digitalWrite(IN4, LOW); digitalWrite(ENB, right);
}

void step(uint8_t blinks, bool left, bool right) {
  for (uint8_t i = 0; i < blinks; i++) {
    digitalWrite(LED_BUILTIN, HIGH); delay(200);
    digitalWrite(LED_BUILTIN, LOW);  delay(200);
  }
  delay(400);
  sides(left, right);
  delay(2000);
  sides(false, false);
  delay(1000);
}

void setup() {
  const uint8_t pins[] = {ENA, IN1, IN2, ENB, IN3, IN4, LED_BUILTIN};
  for (uint8_t p : pins) pinMode(p, OUTPUT);
  sides(false, false);
  delay(2000);
}

void loop() {
  step(1, true, false);
  step(2, false, true);
  step(3, true, true);
}
