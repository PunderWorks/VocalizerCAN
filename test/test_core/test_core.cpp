// test_core.cpp
// The small pieces of src/core: bus timing, FlexCAN buffer packing, the
// patched-in settings, the reply tee, the frame ring and the health.
#include <string.h>
#include <unity.h>

#include <string>

#include "core/blob_header.h"
#include "core/can_timing.h"
#include "core/flexcan_frame.h"
#include "core/frame_ring.h"
#include "core/health.h"
#include "core/reply_tee.h"
#include "core/wrapper_config.h"

using namespace vcan;

void setUp() {}
void tearDown() {}

// ---- Bus timing ------------------------------------------------------------

void test_bus_timing_is_1_mbit_at_80_percent() {
  TEST_ASSERT_TRUE(kBusTiming.valid());
  TEST_ASSERT_EQUAL_UINT32(20, kBusTiming.quanta());
  TEST_ASSERT_EQUAL_UINT32(1000000, kBusTiming.bitrate(kCanClockHz));
  TEST_ASSERT_EQUAL_UINT32(800, kBusTiming.samplePermille());
  TEST_ASSERT_EQUAL_UINT32(0, kCanClockHz % (kBusTiming.prescaler * kBusTiming.quanta()));  // exact
  TEST_ASSERT_EQUAL_UINT8(3, kBusTiming.rjw);  // as the ESP32 boards
}

void test_ctrl1_fields() {
  // PRESDIV 2, RJW 2, PSEG1 6, PSEG2 3, PROPSEG 7 (each minus 1).
  TEST_ASSERT_EQUAL_HEX32((2u << 24) | (2u << 22) | (6u << 19) | (3u << 16) | 7u, kBusTiming.ctrl1());
  FlexcanTiming t = {1, 1, 1, 2, 1};
  TEST_ASSERT_EQUAL_HEX32((0u << 24) | (0u << 22) | (0u << 19) | (1u << 16) | 0u, t.ctrl1());
}

void test_timing_ranges() {
  TEST_ASSERT_FALSE((FlexcanTiming{0, 8, 7, 4, 3}).valid());
  TEST_ASSERT_FALSE((FlexcanTiming{257, 8, 7, 4, 3}).valid());
  TEST_ASSERT_FALSE((FlexcanTiming{3, 9, 7, 4, 3}).valid());
  TEST_ASSERT_FALSE((FlexcanTiming{3, 8, 9, 4, 3}).valid());
  TEST_ASSERT_FALSE((FlexcanTiming{3, 8, 7, 1, 1}).valid());
  TEST_ASSERT_FALSE((FlexcanTiming{3, 8, 7, 4, 5}).valid());
  TEST_ASSERT_FALSE((FlexcanTiming{3, 8, 7, 2, 3}).valid());  // RJW past phase 2
  TEST_ASSERT_TRUE((FlexcanTiming{256, 8, 8, 8, 4}).valid());
}

// ---- FlexCAN buffers ---------------------------------------------------------

static CanardCANFrame frame(uint32_t id, const char *bytes, uint8_t len) {
  CanardCANFrame f;
  memset(&f, 0, sizeof(f));
  f.id = id;
  memcpy(f.data, bytes, len);
  f.data_len = len;
  return f;
}

void test_frame_to_mailbox() {
  CanardCANFrame f = frame(0x1234567 | CANARD_CAN_FRAME_EFF, "\x01\x02\x03\x04\x05", 5);
  MbWords w;
  TEST_ASSERT_TRUE(toMailbox(f, 0xC, &w));
  TEST_ASSERT_EQUAL_HEX32(0x1234567, w.id);
  TEST_ASSERT_EQUAL_HEX32(0x01020304, w.data[0]);
  TEST_ASSERT_EQUAL_HEX32(0x05000000, w.data[1]);
  // Code 0xC, SRR, IDE, DLC 5.
  TEST_ASSERT_EQUAL_HEX32(0x0C000000u | (1u << 22) | (1u << 21) | (5u << 16), w.cs);
}

void test_only_extended_data_frames_are_sent() {
  MbWords w;
  TEST_ASSERT_FALSE(toMailbox(frame(0x123, "", 0), 0xC, &w));  // standard
  TEST_ASSERT_FALSE(toMailbox(frame(0x123 | CANARD_CAN_FRAME_EFF | CANARD_CAN_FRAME_RTR, "", 0), 0xC, &w));
  TEST_ASSERT_FALSE(toMailbox(frame(0x123 | CANARD_CAN_FRAME_EFF | CANARD_CAN_FRAME_ERR, "", 0), 0xC, &w));
  CanardCANFrame big = frame(0x123 | CANARD_CAN_FRAME_EFF, "", 0);
  big.data_len = 9;
  TEST_ASSERT_FALSE(toMailbox(big, 0xC, &w));
}

void test_mailbox_round_trip() {
  for (uint8_t len = 0; len <= 8; len++) {
    CanardCANFrame f = frame(0x1fffffff | CANARD_CAN_FRAME_EFF, "\xa1\xb2\xc3\xd4\xe5\xf6\x07\x18", len);
    MbWords w;
    TEST_ASSERT_TRUE(toMailbox(f, 0xC, &w));
    CanardCANFrame back;
    TEST_ASSERT_TRUE(fromMailbox(w, &back));
    TEST_ASSERT_EQUAL_HEX32(f.id, back.id);
    TEST_ASSERT_EQUAL_UINT8(len, back.data_len);
    TEST_ASSERT_EQUAL_MEMORY(f.data, back.data, 8);
  }
}

void test_received_mailbox() {
  // A received buffer: code 2 (full), IDE, DLC 3, a timestamp, junk past the DLC.
  MbWords w = {0x02000000u | (1u << 21) | (3u << 16) | 0x1234u, 0xE0000000u | 0x0ABCDEFu, {0x11223344u, 0x55667788u}};
  CanardCANFrame f;
  TEST_ASSERT_TRUE(fromMailbox(w, &f));
  TEST_ASSERT_EQUAL_HEX32(0x0ABCDEF | CANARD_CAN_FRAME_EFF, f.id);  // bits above 28 ignored
  TEST_ASSERT_EQUAL_UINT8(3, f.data_len);
  const uint8_t want[8] = {0x11, 0x22, 0x33, 0, 0, 0, 0, 0};
  TEST_ASSERT_EQUAL_MEMORY(want, f.data, 8);
}

void test_received_mailbox_skips_other_frames() {
  CanardCANFrame f;
  MbWords standard = {0x02000000u | (2u << 16), 0x123u << 18, {0, 0}};
  TEST_ASSERT_FALSE(fromMailbox(standard, &f));
  MbWords remote = {0x02000000u | (1u << 21) | (1u << 20), 0x123u, {0, 0}};
  TEST_ASSERT_FALSE(fromMailbox(remote, &f));
  // A DLC of 9-15 means 8 in classic CAN.
  MbWords long_dlc = {(1u << 21) | (15u << 16), 0x1u, {0x01020304u, 0x05060708u}};
  TEST_ASSERT_TRUE(fromMailbox(long_dlc, &f));
  TEST_ASSERT_EQUAL_UINT8(8, f.data_len);
}

// ---- Frame ring -----------------------------------------------------------------

void test_frame_ring_order_and_overflow() {
  FrameRing<4> r;
  CanardCANFrame f = frame(CANARD_CAN_FRAME_EFF, "", 0), out;
  for (uint32_t i = 0; i < 4; i++) {
    f.id = CANARD_CAN_FRAME_EFF | i;
    TEST_ASSERT_TRUE(r.push(f));
  }
  TEST_ASSERT_TRUE(r.full());
  TEST_ASSERT_FALSE(r.push(f));
  TEST_ASSERT_EQUAL_UINT32(1, r.dropped());
  for (uint32_t i = 0; i < 4; i++) {
    TEST_ASSERT_TRUE(r.pop(&out));
    TEST_ASSERT_EQUAL_HEX32(CANARD_CAN_FRAME_EFF | i, out.id);
  }
  TEST_ASSERT_FALSE(r.pop(&out));
}

void test_frame_ring_indices_wrap() {
  FrameRing<256> r;
  CanardCANFrame f = frame(CANARD_CAN_FRAME_EFF, "", 0), out;
  for (uint32_t i = 0; i < 70000; i++) {  // past the 16-bit index wrap
    f.id = CANARD_CAN_FRAME_EFF | i;
    TEST_ASSERT_TRUE(r.push(f));
    TEST_ASSERT_TRUE(r.pop(&out));
    TEST_ASSERT_EQUAL_HEX32(f.id, out.id);
  }
  TEST_ASSERT_EQUAL_UINT16(0, r.size());
}

// ---- Settings -------------------------------------------------------------------

static WrapperConfig goodConfig() {
  WrapperConfig c;
  memset(&c, 0, sizeof(c));
  c.magic = kConfigMagic;
  c.layout = kConfigLayout;
  c.nodeId = 50;
  strcpy(c.label, "dome-vocalizer");
  return c;
}

void test_config_valid() {
  WrapperConfig c = goodConfig();
  TEST_ASSERT_TRUE(configValid(c));
  c.label[0] = 0;  // no label is fine
  TEST_ASSERT_TRUE(configValid(c));
  memset(c.label, 'a', kLabelMax);
  c.label[kLabelMax] = 0;  // 32 characters
  TEST_ASSERT_TRUE(configValid(c));
  c.nodeId = 1;
  TEST_ASSERT_TRUE(configValid(c));
  c.nodeId = 127;
  TEST_ASSERT_TRUE(configValid(c));
}

void test_config_invalid() {
  WrapperConfig c = goodConfig();
  c.magic = 0xFFFFFFFF;  // erased flash
  TEST_ASSERT_FALSE(configValid(c));
  c = goodConfig();
  c.layout = 2;
  TEST_ASSERT_FALSE(configValid(c));
  c = goodConfig();
  c.nodeId = 0;
  TEST_ASSERT_FALSE(configValid(c));
  c.nodeId = 128;
  TEST_ASSERT_FALSE(configValid(c));
  c = goodConfig();
  c.label[3] = '\n';
  TEST_ASSERT_FALSE(configValid(c));
  c = goodConfig();
  memset(c.label, 'a', sizeof(c.label));  // no terminator
  TEST_ASSERT_FALSE(configValid(c));
}

// The layouts patch_hcr.py relies on (it packs '<IBB2s33s3s' and reads
// '<10I16s').
void test_shared_layouts() {
  TEST_ASSERT_EQUAL(44, sizeof(WrapperConfig));
  TEST_ASSERT_EQUAL(56, sizeof(BlobHeader));
  TEST_ASSERT_EQUAL_HEX32(0x47464356, kConfigMagic);
  TEST_ASSERT_EQUAL_HEX32(0x4E414356, kBlobMagic);
  TEST_ASSERT_EQUAL_MEMORY("VCFG", &kConfigMagic, 4);  // little-endian, as on the Teensy
  TEST_ASSERT_EQUAL_MEMORY("VCAN", &kBlobMagic, 4);
}

// ---- Reply tee ------------------------------------------------------------------

static std::string drain(ReplyTee &t) {
  std::string out;
  uint8_t buf[16];
  uint16_t n;
  while ((n = t.peek(buf, sizeof(buf))) > 0) {
    out.append((const char *)buf, n);
    t.drop(n);
  }
  return out;
}

void test_tee_frames_replies_as_on_serial() {
  uint8_t buf[64];
  ReplyTee t(buf, sizeof(buf));
  TEST_ASSERT_TRUE(t.onReply("QL,0,0,3249,0000Leia.wav", 24));
  TEST_ASSERT_TRUE(t.onReply("", 0));
  TEST_ASSERT_EQUAL_STRING("<QL,0,0,3249,0000Leia.wav>\r\n<>\r\n", drain(t).c_str());
  TEST_ASSERT_EQUAL_UINT32(2, t.replies());
}

void test_tee_drops_a_reply_that_does_not_fit_whole() {
  uint8_t buf[16];
  ReplyTee t(buf, sizeof(buf));
  TEST_ASSERT_TRUE(t.onReply("12345678", 8));     // 12 bytes framed
  TEST_ASSERT_FALSE(t.onReply("abc", 3));         // needs 7, 4 left
  TEST_ASSERT_TRUE(t.onReply("", 0));             // needs 4: fits exactly
  TEST_ASSERT_EQUAL_UINT32(1, t.dropped());
  TEST_ASSERT_EQUAL_STRING("<12345678>\r\n<>\r\n", drain(t).c_str());
}

// ---- Health ---------------------------------------------------------------------

void test_health() {
  TEST_ASSERT_EQUAL(UAVCAN_PROTOCOL_NODESTATUS_HEALTH_OK, vocalizerHealth(BusCondition::kActive, true));
  TEST_ASSERT_EQUAL(UAVCAN_PROTOCOL_NODESTATUS_HEALTH_WARNING, vocalizerHealth(BusCondition::kActive, false));
  TEST_ASSERT_EQUAL(UAVCAN_PROTOCOL_NODESTATUS_HEALTH_WARNING, vocalizerHealth(BusCondition::kPassive, true));
  TEST_ASSERT_EQUAL(UAVCAN_PROTOCOL_NODESTATUS_HEALTH_ERROR, vocalizerHealth(BusCondition::kBusOff, true));
  TEST_ASSERT_EQUAL(UAVCAN_PROTOCOL_NODESTATUS_HEALTH_ERROR, vocalizerHealth(BusCondition::kBusOff, false));
}

int main(int, char **) {
  UNITY_BEGIN();
  RUN_TEST(test_bus_timing_is_1_mbit_at_80_percent);
  RUN_TEST(test_ctrl1_fields);
  RUN_TEST(test_timing_ranges);
  RUN_TEST(test_frame_to_mailbox);
  RUN_TEST(test_only_extended_data_frames_are_sent);
  RUN_TEST(test_mailbox_round_trip);
  RUN_TEST(test_received_mailbox);
  RUN_TEST(test_received_mailbox_skips_other_frames);
  RUN_TEST(test_frame_ring_order_and_overflow);
  RUN_TEST(test_frame_ring_indices_wrap);
  RUN_TEST(test_config_valid);
  RUN_TEST(test_config_invalid);
  RUN_TEST(test_shared_layouts);
  RUN_TEST(test_tee_frames_replies_as_on_serial);
  RUN_TEST(test_tee_drops_a_reply_that_does_not_fit_whole);
  RUN_TEST(test_health);
  return UNITY_END();
}
