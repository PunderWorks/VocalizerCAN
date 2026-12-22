// test_bridge.cpp
// The vocalizer node end to end on a simulated bus, against a host using
// PunderCAN's SerialHost and SerialLink as Amidala does (hcrlink 2, an HCR
// behind a bridge). The vocalizer is wired as src/main.cpp wires it; HCR's
// token processor is a fake that records tokens and answers Q tokens through
// the reply tee, as the hooked reply sender does on the Teensy.
#include <string.h>
#include <unity.h>

#include <string>
#include <vector>

#include <punder_can/node_ids.h>
#include <punder_can/serial_bridge.h>
#include <punder_can/serial_link.h>
#include <punder_can/static_node.h>

#include "core/command_framer.h"
#include "core/command_pump.h"
#include "core/reply_tee.h"
#include "sim_bus.h"

using namespace punder_can;
using vcan::CommandFramer;
using vcan::CommandPump;
using vcan::ReplyTee;
using vcan::VirtualUart;

namespace {

constexpr uint8_t kHost = node_ids::kAmidala;
constexpr uint8_t kVocalizer = node_ids::kVocalizer;
constexpr uint32_t kT0 = 1000;

typedef StaticNode<4096, 16, 12, 4, 4, 8, 8> VocalizerNode;  // as main.cpp

struct FakeHcr {
  ReplyTee *tee = nullptr;
  std::vector<std::string> tokens;
  static void onToken(void *ctx, char *token) {
    FakeHcr *h = static_cast<FakeHcr *>(ctx);
    h->tokens.push_back(token);
    if (token[0] == 'Q') {
      std::string reply = std::string(token) + ",answer";
      h->tee->onReply(reply.data(), reply.size());
    }
  }
};

struct Received {
  std::string bytes;
  static void on(void *ctx, const uint8_t *data, uint8_t len) {
    static_cast<Received *>(ctx)->bytes.append((const char *)data, len);
  }
};

struct Configured {
  int calls = 0;
  CallStatus status = CallStatus::kOk;
  uint8_t result = 0xFF;
  uint32_t baud = 0;
  static void on(void *ctx, CallStatus s, uint8_t result, uint32_t baud) {
    Configured *c = static_cast<Configured *>(ctx);
    c->calls++;
    c->status = s;
    c->result = result;
    c->baud = baud;
  }
};

struct PortInfoSeen {
  int calls = 0;
  uint8_t profile = 0xFF;
  std::string label;
};

struct Rig {
  sim::SimBus bus;

  // The vocalizer, as main.cpp builds it.
  uint8_t toHost[512];
  uint8_t toDevice[512];
  uint8_t teeBuf[2048];
  VocalizerNode node;
  SerialBridge bridge;
  VirtualUart uart;
  SerialBridgePort port{0, toHost, sizeof(toHost), toDevice, sizeof(toDevice), uart};
  ReplyTee tee{teeBuf, sizeof(teeBuf)};
  FakeHcr hcr;
  CommandFramer framer{FakeHcr::onToken, &hcr};
  CommandPump pump{port, framer, tee};

  // The host (Amidala's role).
  AmidalaNode hostNode;
  SerialHost host;
  uint8_t linkBuf[1024];
  SerialLink link{kVocalizer, 0, linkBuf, sizeof(linkBuf)};
  Received got;
  Configured conf;

  uint32_t now = kT0;

  explicit Rig(const char *label = "vocalizer") {
    hcr.tee = &tee;
    Identity id;
    id.name = "com.punderworks.vocalizercan";
    id.hwMajor = 1;
    node.setIdentity(id);
    TEST_ASSERT_TRUE(bridge.attach(node));
    TEST_ASSERT_TRUE(bridge.add(port));
    TEST_ASSERT_TRUE(port.setInfo(serial::kProfileHcr, label));
    TEST_ASSERT_TRUE(host.attach(hostNode));
    TEST_ASSERT_TRUE(host.add(link));
    link.setReceiver(Received::on, &got);
    hostNode.start(kHost, bus.attach(hostNode), kT0);
    node.start(kVocalizer, bus.attach(node), kT0);
    run(Node::kListenMs + hostNode.askDelayMs() + node.askDelayMs() + 200);
  }

  // One main loop of each node per millisecond: the vocalizer's is main.cpp's
  // poll() (pump, bridge tick, node tick).
  void run(uint32_t ms) {
    for (uint32_t i = 0; i < ms; i++) {
      now++;
      pump.service(now);
      bridge.tick(now);
      host.tick(now);
      bus.step(now);
    }
  }

  void configure() {
    TEST_ASSERT_TRUE(link.configure(0, serial::kFormat8N1, Configured::on, &conf) != 0);
    run(20);
    TEST_ASSERT_EQUAL(1, conf.calls);
    TEST_ASSERT_EQUAL((int)CallStatus::kOk, (int)conf.status);
  }

  void send(const std::string &s) {
    TEST_ASSERT_EQUAL(s.size(), link.write((const uint8_t *)s.data(), (uint16_t)s.size()));
    run(20);
  }
};

}  // namespace

void setUp() {}
void tearDown() {}

void test_host_claims_the_port_at_hcr_baud() {
  Rig r;
  r.configure();
  TEST_ASSERT_EQUAL_UINT8(serial::kResultOk, r.conf.result);
  TEST_ASSERT_EQUAL_UINT32(9600, r.conf.baud);
  TEST_ASSERT_EQUAL_UINT8(kHost, r.port.host());
}

// As Amidala sends a stimulus: "\n<SH1>\n" (HumanCyborgRelationsAPI framing).
void test_host_commands_reach_hcr_as_tokens() {
  Rig r;
  r.configure();
  r.send("\n<SH1,MM>\n");
  TEST_ASSERT_EQUAL(2, r.hcr.tokens.size());
  TEST_ASSERT_EQUAL_STRING("SH1", r.hcr.tokens[0].c_str());
  TEST_ASSERT_EQUAL_STRING("MM", r.hcr.tokens[1].c_str());
}

void test_a_command_split_across_messages() {
  Rig r;
  r.configure();
  r.send("<SM");
  TEST_ASSERT_EQUAL(0, r.hcr.tokens.size());
  r.send("1>");
  TEST_ASSERT_EQUAL(1, r.hcr.tokens.size());
  TEST_ASSERT_EQUAL_STRING("SM1", r.hcr.tokens[0].c_str());
}

void test_query_replies_reach_the_host() {
  Rig r;
  r.configure();
  r.send("<QL0>");
  TEST_ASSERT_EQUAL_STRING("<QL0,answer>\r\n", r.got.bytes.c_str());
}

// HCR replies to every port, whichever asked: a reply to a serial-port query
// reaches the CAN host too.
void test_replies_to_other_ports_reach_the_host() {
  Rig r;
  r.configure();
  r.tee.onReply("QV,50", 5);  // as if Serial1 had asked
  r.run(20);
  TEST_ASSERT_EQUAL_STRING("<QV,50>\r\n", r.got.bytes.c_str());
}

void test_replies_with_no_host_are_discarded() {
  Rig r;
  r.tee.onReply("QV,50", 5);
  r.run(20);
  TEST_ASSERT_EQUAL(0, r.tee.pending());
  TEST_ASSERT_EQUAL_UINT32(9, r.pump.repliesDiscarded());
  r.configure();
  r.run(20);
  TEST_ASSERT_EQUAL_STRING("", r.got.bytes.c_str());  // nothing stale
}

// A long run of queries (Amidala walking the WAV list): every reply arrives,
// in order, through the bridge port's credit window.
void test_many_replies_arrive_in_order() {
  Rig r;
  r.configure();
  std::string want;
  for (int i = 0; i < 60; i++) {
    std::string q = "<QL" + std::to_string(i) + ">";
    r.send(q);
    want += "<QL" + std::to_string(i) + ",answer>\r\n";
  }
  r.run(200);
  TEST_ASSERT_EQUAL_STRING(want.c_str(), r.got.bytes.c_str());
}

void test_get_port_info_reports_the_hcr_profile_and_label() {
  Rig r("dome-vocalizer");
  PortInfoSeen seen;
  auto cb = [](void *ctx, CallStatus s, const SerialPortInfo *info) {
    PortInfoSeen *p = static_cast<PortInfoSeen *>(ctx);
    p->calls++;
    if (s == CallStatus::kOk && info && info->result == serial::kResultOk) {
      p->profile = info->profile;
      p->label = info->label;
    }
  };
  TEST_ASSERT_TRUE(r.host.requestPortInfo(kVocalizer, 0, cb, &seen) != 0);
  r.run(20);
  TEST_ASSERT_EQUAL(1, seen.calls);
  TEST_ASSERT_EQUAL_UINT8(serial::kProfileHcr, seen.profile);
  TEST_ASSERT_EQUAL_STRING("dome-vocalizer", seen.label.c_str());
}

void test_virtual_uart_accepts_any_rate_and_changes_nothing() {
  VirtualUart u;
  uint32_t actual = 0;
  TEST_ASSERT_EQUAL_UINT8(serial::kResultOk, u.apply(0, serial::kFormat8N1, &actual));
  TEST_ASSERT_EQUAL_UINT32(9600, actual);
  TEST_ASSERT_EQUAL_UINT8(serial::kResultOk, u.apply(115200, serial::kFormat8E1, &actual));
  TEST_ASSERT_EQUAL_UINT32(115200, actual);
  TEST_ASSERT_EQUAL_UINT32(115200, u.baud());
  TEST_ASSERT_EQUAL_UINT8(serial::kFormat8E1, u.format());
  TEST_ASSERT_EQUAL_UINT8(serial::kResultBadBaud, u.apply(300, serial::kFormat8N1, &actual));
  TEST_ASSERT_EQUAL_UINT8(serial::kResultBadBaud, u.apply(2000000, serial::kFormat8N1, &actual));
  TEST_ASSERT_EQUAL_UINT32(115200, actual);  // unchanged
}

int main(int, char **) {
  UNITY_BEGIN();
  RUN_TEST(test_host_claims_the_port_at_hcr_baud);
  RUN_TEST(test_host_commands_reach_hcr_as_tokens);
  RUN_TEST(test_a_command_split_across_messages);
  RUN_TEST(test_query_replies_reach_the_host);
  RUN_TEST(test_replies_to_other_ports_reach_the_host);
  RUN_TEST(test_replies_with_no_host_are_discarded);
  RUN_TEST(test_many_replies_arrive_in_order);
  RUN_TEST(test_get_port_info_reports_the_hcr_profile_and_label);
  RUN_TEST(test_virtual_uart_accepts_any_rate_and_changes_nothing);
  return UNITY_END();
}
