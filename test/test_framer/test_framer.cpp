// test_framer.cpp
// The CommandFramer against the original HCR v7 firmware: every case in
// hcr7_framing_golden.h was fed to the original's own serial framing running
// in an emulator (scripts/firmware/hcr_framing_golden.py), and the framer
// must hand on exactly the tokens the original did.
#include <string.h>
#include <unity.h>

#include <string>
#include <vector>

#include "core/command_framer.h"
#include "hcr7_framing_golden.h"

using vcan::CommandFramer;

namespace {

struct Collected {
  std::vector<std::string> tokens;
  static void on(void *ctx, char *token) { static_cast<Collected *>(ctx)->tokens.push_back(token); }
};

std::string printable(const char *s, size_t n) {
  std::string out;
  for (size_t i = 0; i < n && out.size() < 80; i++) {
    unsigned char c = (unsigned char)s[i];
    if (c >= 0x20 && c < 0x7f) {
      out += (char)c;
    } else {
      char buf[8];
      snprintf(buf, sizeof(buf), "\\x%02x", c);
      out += buf;
    }
  }
  return out;
}

}  // namespace

void setUp() {}
void tearDown() {}

void test_matches_the_original_case_for_case() {
  size_t cases = sizeof(kFramingGolden) / sizeof(kFramingGolden[0]);
  TEST_ASSERT_TRUE(cases > 400);
  for (size_t i = 0; i < cases; i++) {
    const FramingGolden &g = kFramingGolden[i];
    Collected got;
    CommandFramer f(Collected::on, &got);
    f.push((const uint8_t *)g.input, g.inputLen);
    std::string where = "case " + std::to_string(i) + ": " + printable(g.input, g.inputLen);
    TEST_ASSERT_EQUAL_MESSAGE(g.tokenCount, got.tokens.size(), where.c_str());
    for (size_t t = 0; t < g.tokenCount; t++)
      TEST_ASSERT_EQUAL_STRING_MESSAGE(g.tokens[t], got.tokens[t].c_str(), where.c_str());
  }
}

// The original reads a port a few bytes at a time; where a chunk ends
// doesn't matter. Every golden case, fed one byte per push.
void test_byte_at_a_time_is_the_same() {
  size_t cases = sizeof(kFramingGolden) / sizeof(kFramingGolden[0]);
  for (size_t i = 0; i < cases; i++) {
    const FramingGolden &g = kFramingGolden[i];
    Collected got;
    CommandFramer f(Collected::on, &got);
    for (size_t b = 0; b < g.inputLen; b++) f.push((uint8_t)g.input[b]);
    TEST_ASSERT_EQUAL(g.tokenCount, got.tokens.size());
    for (size_t t = 0; t < g.tokenCount; t++) TEST_ASSERT_EQUAL_STRING(g.tokens[t], got.tokens[t].c_str());
  }
}

void test_a_line_carries_over_between_pushes() {
  Collected got;
  CommandFramer f(Collected::on, &got);
  f.push((const uint8_t *)"\n<SH", 4);
  TEST_ASSERT_EQUAL(0, got.tokens.size());
  TEST_ASSERT_EQUAL(3, f.pending());
  f.push((const uint8_t *)"1,MM>\n", 6);
  TEST_ASSERT_EQUAL(2, got.tokens.size());
  TEST_ASSERT_EQUAL_STRING("SH1", got.tokens[0].c_str());
  TEST_ASSERT_EQUAL_STRING("MM", got.tokens[1].c_str());
  TEST_ASSERT_EQUAL(0, f.pending());
}

void test_counts_what_it_drops() {
  Collected got;
  CommandFramer f(Collected::on, &got);
  std::string longToken = "<" + std::string(40, 'X') + ",MM>";
  f.push((const uint8_t *)longToken.data(), longToken.size());
  TEST_ASSERT_EQUAL(1, f.tokensDropped());
  std::string longLine = "<" + std::string(300, 'Z') + ">";
  f.push((const uint8_t *)longLine.data(), longLine.size());
  TEST_ASSERT_EQUAL(1, f.linesDropped());
  // After a dropped line the framer is back to normal.
  f.push((const uint8_t *)"<SH1>", 5);
  TEST_ASSERT_EQUAL_STRING("SH1", got.tokens.back().c_str());
}

// HCR's token processor gets a writable buffer, as its own is.
void test_token_buffer_is_writable_and_terminated() {
  struct Sink {
    static void on(void *ctx, char *token) {
      size_t n = strlen(token);
      *static_cast<size_t *>(ctx) = n;
      if (n) token[0] = 'x';  // must not crash or affect the next token
    }
  };
  size_t last = 99;
  CommandFramer f(Sink::on, &last);
  std::string max = "<" + std::string(31, 'A') + ">";
  f.push((const uint8_t *)max.data(), max.size());
  TEST_ASSERT_EQUAL(31, last);
}

int main(int, char **) {
  UNITY_BEGIN();
  RUN_TEST(test_matches_the_original_case_for_case);
  RUN_TEST(test_byte_at_a_time_is_the_same);
  RUN_TEST(test_a_line_carries_over_between_pushes);
  RUN_TEST(test_counts_what_it_drops);
  RUN_TEST(test_token_buffer_is_writable_and_terminated);
  return UNITY_END();
}
