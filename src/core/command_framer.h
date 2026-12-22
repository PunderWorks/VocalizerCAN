// command_framer.h
// Splits the bytes a CAN host sends into HCR command tokens, the way the
// original firmware (v7) splits each of its serial ports' input, so a command
// does the same over CAN as over a serial port. Checked case for case against
// the original running in an emulator (test/test_framer).
//
// The rules, as v7 has them:
// - A line ends at '>', NUL, '\n' or '\r'. An empty line does nothing.
// - A line holds at most 255 bytes; a longer one is dropped whole.
// - Within a line, nothing counts until a '<'. Each '<' starts over: the
//   token in progress is thrown away.
// - After a '<', tokens end at ',' and at the end of the line. Every token is
//   passed on, empty ones included (HCR ignores them).
// - A token holds at most 31 bytes; a longer one is dropped, and the next
//   starts at the following ','.
#pragma once

#include <stddef.h>
#include <stdint.h>

namespace vcan {

class CommandFramer {
public:
  static constexpr size_t kLineMax = 255;
  static constexpr size_t kTokenMax = 31;

  // Called once per token, NUL-terminated. The buffer is only valid during
  // the call, but it is writable, as HCR's own token buffer is.
  typedef void (*TokenSink)(void *ctx, char *token);

  CommandFramer(TokenSink sink, void *ctx) : fSink(sink), fCtx(ctx) {}

  void push(uint8_t c);
  void push(const uint8_t *data, size_t len) {
    for (size_t i = 0; i < len; i++) push(data[i]);
  }

  // Bytes held for an unfinished line.
  size_t pending() const { return fLen; }
  uint32_t linesDropped() const { return fLinesDropped; }
  uint32_t tokensDropped() const { return fTokensDropped; }

private:
  void parseLine();

  TokenSink fSink;
  void *fCtx;
  uint8_t fLine[kLineMax];
  size_t fLen = 0;
  bool fOverflow = false;
  uint32_t fLinesDropped = 0;
  uint32_t fTokensDropped = 0;
};

}  // namespace vcan
