// command_framer.cpp
#include "core/command_framer.h"

namespace vcan {

namespace {
bool endsLine(uint8_t c) { return c == '>' || c == 0 || c == '\n' || c == '\r'; }
}  // namespace

void CommandFramer::push(uint8_t c) {
  if (endsLine(c)) {
    if (fOverflow) {
      fLinesDropped++;
    } else if (fLen > 0) {
      parseLine();
    }
    fLen = 0;
    fOverflow = false;
  } else if (fLen < kLineMax) {
    fLine[fLen++] = c;
  } else {
    fOverflow = true;
  }
}

void CommandFramer::parseLine() {
  char token[kTokenMax + 1];
  size_t tokenLen = 0;
  bool tokenOverflow = false;
  bool started = false;
  // One step past the end: the end of the line ends the last token.
  for (size_t i = 0; i <= fLen; i++) {
    uint8_t c = i < fLen ? fLine[i] : 0;
    if (c == '<') {
      started = true;
      tokenLen = 0;
      tokenOverflow = false;
      continue;
    }
    if (!started) continue;
    if (c == ',' || c == 0) {
      if (tokenOverflow) {
        fTokensDropped++;
      } else {
        token[tokenLen] = 0;
        fSink(fCtx, token);
      }
      tokenLen = 0;
      tokenOverflow = false;
    } else if (tokenLen < kTokenMax) {
      token[tokenLen++] = (char)c;
    } else {
      tokenOverflow = true;
    }
  }
}

}  // namespace vcan
