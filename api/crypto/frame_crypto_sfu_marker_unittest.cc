/*
 * Copyright 2026 Stream
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
#include "api/crypto/frame_crypto_sfu_marker.h"

#include <cstdint>
#include <initializer_list>
#include <optional>
#include <vector>

#include "api/crypto/frame_crypto_transformer.h"
#include "modules/rtp_rtcp/source/video_rtp_depacketizer.h"
#include "modules/rtp_rtcp/source/video_rtp_depacketizer_h264.h"
#include "modules/video_coding/h264_sps_pps_tracker.h"
#include "rtc_base/copy_on_write_buffer.h"
#include "test/gmock.h"
#include "test/gtest.h"

namespace webrtc {
namespace {

using ::testing::ElementsAreArray;

using Bytes = std::vector<uint8_t>;

constexpr auto kAudio = FrameCryptorTransformer::MediaType::kAudioFrame;
constexpr auto kVideo = FrameCryptorTransformer::MediaType::kVideoFrame;

const Bytes kStart4 = {0, 0, 0, 1};
const Bytes kStart3 = {0, 0, 1};
const Bytes kSps = {0x67, 0x42, 0xc0, 0x1f, 0x0f, 0xd9, 0x1f, 0x88,
                    0x88, 0x84, 0x00, 0x00, 0x03, 0x00, 0x04, 0x00,
                    0x00, 0x03, 0x00, 0xc8, 0x3c, 0x60, 0xc9, 0x20};
const Bytes kPps = {0x68, 0x87, 0xcb, 0x83, 0xcb, 0x20};
const Bytes kIdr = {0x65, 0x88, 0x84, 0x0a, 0xf2,
                    0x62, 0x80, 0x00, 0xa7, 0xbe};
const Bytes kVp8 = {0x10, 0x02, 0x00, 0x9d, 0x01, 0x2a, 0x08, 0x00,
                    0x08, 0x00, 0x00, 0x47, 0x08, 0x85, 0x85, 0x88,
                    0x85, 0x84, 0x88, 0x02, 0x02, 0x00, 0x0c, 0x0d,
                    0x60, 0x00, 0xfe, 0xff, 0xab, 0x50, 0x80};
const Bytes kMarker = {0xa1, 0xa2, 0xa3, 0xa4, 0xa5, 0xa6, 0xa7, 0xa8,
                       0xa9, 0xaa, 0xab, 0xac, 0xad, 0xae, 0xaf, 0xb0};

Bytes Concat(std::initializer_list<Bytes> parts) {
  Bytes out;
  for (const Bytes& part : parts) {
    out.insert(out.end(), part.begin(), part.end());
  }
  return out;
}

Bytes OpusSilence() {
  Bytes out(80, 0);
  out[0] = 0xf8;
  out[1] = 0xff;
  out[2] = 0xfe;
  return out;
}

// What a frame transform receives for one STAP-A packet with `nal_units`.
Bytes Depacketize(std::initializer_list<Bytes> nal_units) {
  Bytes packet = {0x18};
  for (const Bytes& unit : nal_units) {
    packet.push_back(static_cast<uint8_t>(unit.size() >> 8));
    packet.push_back(static_cast<uint8_t>(unit.size()));
    packet.insert(packet.end(), unit.begin(), unit.end());
  }
  VideoRtpDepacketizerH264 depacketizer;
  std::optional<VideoRtpDepacketizer::ParsedRtpPayload> parsed =
      depacketizer.Parse(CopyOnWriteBuffer(packet));
  if (!parsed) {
    ADD_FAILURE() << "The depacketizer rejected the packet.";
    return {};
  }
  video_coding::H264SpsPpsTracker tracker;
  auto fixed = tracker.CopyAndFixBitstream(parsed->video_payload,
                                           &parsed->video_header);
  EXPECT_EQ(fixed.action, video_coding::H264SpsPpsTracker::kInsert);
  return Bytes(fixed.bitstream.cdata(),
               fixed.bitstream.cdata() + fixed.bitstream.size());
}

TEST(FrameCryptoSfuMarker, EndsWithMarker) {
  EXPECT_TRUE(EndsWithSfuFrameMarker(Concat({{1, 2}, kMarker}), kMarker));
  EXPECT_TRUE(EndsWithSfuFrameMarker(kMarker, kMarker));
  EXPECT_FALSE(EndsWithSfuFrameMarker(Concat({kMarker, {1}}), kMarker));
  EXPECT_FALSE(EndsWithSfuFrameMarker(Bytes(kMarker.begin() + 1, kMarker.end()),
                                      kMarker));
  EXPECT_FALSE(EndsWithSfuFrameMarker(Bytes(), kMarker));
}

TEST(FrameCryptoSfuMarker, MarkerHasNoFixedLength) {
  EXPECT_TRUE(EndsWithSfuFrameMarker(Bytes({1, 2, 3}), Bytes({3})));
  Bytes longer(33, 0x5a);
  EXPECT_TRUE(EndsWithSfuFrameMarker(Concat({{1}, longer}), longer));
}

TEST(FrameCryptoSfuMarker, NoMarkerMatchesNothing) {
  EXPECT_FALSE(EndsWithSfuFrameMarker(Bytes({1, 2, 3}), Bytes()));
  EXPECT_FALSE(EndsWithSfuFrameMarker(Bytes(), Bytes()));
}

TEST(FrameCryptoSfuMarker, KnowsOpusSilenceOnAudioOnly) {
  EXPECT_TRUE(IsKnownSfuFrame(OpusSilence(), kAudio));
  EXPECT_FALSE(IsKnownSfuFrame(OpusSilence(), kVideo));

  Bytes changed = OpusSilence();
  changed.back() = 1;
  EXPECT_FALSE(IsKnownSfuFrame(changed, kAudio));
  EXPECT_FALSE(IsKnownSfuFrame(Bytes({0xf8, 0xff, 0xfe}), kAudio));
  EXPECT_FALSE(IsKnownSfuFrame(Concat({OpusSilence(), {0}}), kAudio));
  EXPECT_FALSE(IsKnownSfuFrame(Bytes(), kAudio));
}

TEST(FrameCryptoSfuMarker, KnowsVp8KeyFrameOnVideoOnly) {
  EXPECT_TRUE(IsKnownSfuFrame(kVp8, kVideo));
  EXPECT_FALSE(IsKnownSfuFrame(kVp8, kAudio));

  Bytes changed = kVp8;
  changed[20] ^= 1;
  EXPECT_FALSE(IsKnownSfuFrame(changed, kVideo));
  EXPECT_FALSE(IsKnownSfuFrame(Concat({kVp8, {0}}), kVideo));
  EXPECT_FALSE(IsKnownSfuFrame(Bytes(), kVideo));
}

TEST(FrameCryptoSfuMarker, KnowsH264KeyFrameWithEitherStartCode) {
  EXPECT_TRUE(IsKnownSfuFrame(
      Concat({kStart4, kSps, kStart4, kPps, kStart4, kIdr}), kVideo));
  EXPECT_TRUE(IsKnownSfuFrame(
      Concat({kStart3, kSps, kStart3, kPps, kStart3, kIdr}), kVideo));
  EXPECT_TRUE(IsKnownSfuFrame(
      Concat({kStart4, kSps, kStart3, kPps, kStart3, kIdr}), kVideo));
  EXPECT_FALSE(IsKnownSfuFrame(
      Concat({kStart4, kSps, kStart4, kPps, kStart4, kIdr}), kAudio));
}

TEST(FrameCryptoSfuMarker, RejectsOtherH264Frames) {
  const Bytes sps = Concat({kStart4, kSps});
  const Bytes pps = Concat({kStart4, kPps});
  const Bytes idr = Concat({kStart4, kIdr});
  // Missing, reordered, repeated or extra units.
  EXPECT_FALSE(IsKnownSfuFrame(Concat({sps, pps}), kVideo));
  EXPECT_FALSE(IsKnownSfuFrame(idr, kVideo));
  EXPECT_FALSE(IsKnownSfuFrame(Concat({pps, sps, idr}), kVideo));
  EXPECT_FALSE(IsKnownSfuFrame(Concat({sps, pps, idr, idr}), kVideo));
  // Bytes before, between or after the units.
  EXPECT_FALSE(IsKnownSfuFrame(Concat({{0}, sps, pps, idr}), kVideo));
  EXPECT_FALSE(IsKnownSfuFrame(Concat({sps, {0}, pps, idr}), kVideo));
  EXPECT_FALSE(IsKnownSfuFrame(Concat({sps, pps, idr, {0}}), kVideo));
  // No start codes, or a changed byte in a unit.
  EXPECT_FALSE(IsKnownSfuFrame(Concat({kSps, kPps, kIdr}), kVideo));
  Bytes changed = Concat({sps, pps, idr});
  changed.back() ^= 1;
  EXPECT_FALSE(IsKnownSfuFrame(changed, kVideo));
}

// The depacketizer may rewrite an SPS. This one must come out unchanged, or a
// marked H.264 key frame would never match.
TEST(FrameCryptoSfuMarker, H264KeyFrameSurvivesTheDepacketizer) {
  const Bytes frame = Depacketize({kSps, kPps, Concat({kIdr, kMarker})});
  EXPECT_THAT(frame, ElementsAreArray(Concat({kStart4, kSps, kStart4, kPps,
                                              kStart4, kIdr, kMarker})));
  ASSERT_TRUE(EndsWithSfuFrameMarker(frame, kMarker));
  EXPECT_TRUE(IsKnownSfuFrame(
      Bytes(frame.begin(), frame.end() - kMarker.size()), kVideo));
}

}  // namespace
}  // namespace webrtc
