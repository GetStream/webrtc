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

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>

#include "api/array_view.h"
#include "api/crypto/frame_crypto_transformer.h"

namespace webrtc {
namespace {

// 20 ms of CELT silence, zero-padded to 80 bytes.
constexpr std::array<uint8_t, 80> kOpusSilence = {0xf8, 0xff, 0xfe};

// 8x8 key frame, without the RTP payload descriptor.
constexpr uint8_t kVp8KeyFrame[] = {
    0x10, 0x02, 0x00, 0x9d, 0x01, 0x2a, 0x08, 0x00, 0x08, 0x00, 0x00,
    0x47, 0x08, 0x85, 0x85, 0x88, 0x85, 0x84, 0x88, 0x02, 0x02, 0x00,
    0x0c, 0x0d, 0x60, 0x00, 0xfe, 0xff, 0xab, 0x50, 0x80};

// 2x2 key frame. The SPS already limits frame reordering in its VUI, so the
// depacketizer (SpsVuiRewriter) leaves it as sent.
constexpr uint8_t kH264Sps[] = {0x67, 0x42, 0xc0, 0x1f, 0x0f, 0xd9, 0x1f, 0x88,
                                0x88, 0x84, 0x00, 0x00, 0x03, 0x00, 0x04, 0x00,
                                0x00, 0x03, 0x00, 0xc8, 0x3c, 0x60, 0xc9, 0x20};
constexpr uint8_t kH264Pps[] = {0x68, 0x87, 0xcb, 0x83, 0xcb, 0x20};
constexpr uint8_t kH264Idr[] = {0x65, 0x88, 0x84, 0x0a, 0xf2,
                                0x62, 0x80, 0x00, 0xa7, 0xbe};

bool Equals(ArrayView<const uint8_t> a, ArrayView<const uint8_t> b) {
  return std::equal(a.begin(), a.end(), b.begin(), b.end());
}

// Removes `prefix` from the front of `data`. False if it is not there.
bool Consume(ArrayView<const uint8_t> prefix, ArrayView<const uint8_t>* data) {
  if (data->size() < prefix.size() ||
      !Equals(data->subspan(0, prefix.size()), prefix)) {
    return false;
  }
  *data = data->subspan(prefix.size());
  return true;
}

bool ConsumeNalUnit(ArrayView<const uint8_t> unit,
                    ArrayView<const uint8_t>* data) {
  static constexpr uint8_t kLongStartCode[] = {0, 0, 0, 1};
  static constexpr uint8_t kShortStartCode[] = {0, 0, 1};
  return (Consume(kLongStartCode, data) || Consume(kShortStartCode, data)) &&
         Consume(unit, data);
}

bool IsH264KeyFrame(ArrayView<const uint8_t> payload) {
  return ConsumeNalUnit(kH264Sps, &payload) &&
         ConsumeNalUnit(kH264Pps, &payload) &&
         ConsumeNalUnit(kH264Idr, &payload) && payload.empty();
}

}  // namespace

bool EndsWithSfuFrameMarker(ArrayView<const uint8_t> frame,
                            ArrayView<const uint8_t> marker) {
  return !marker.empty() && frame.size() >= marker.size() &&
         Equals(frame.subspan(frame.size() - marker.size()), marker);
}

bool IsKnownSfuFrame(ArrayView<const uint8_t> payload,
                     FrameCryptorTransformer::MediaType media_type) {
  if (media_type == FrameCryptorTransformer::MediaType::kAudioFrame) {
    return Equals(payload, kOpusSilence);
  }
  return Equals(payload, kVp8KeyFrame) || IsH264KeyFrame(payload);
}

}  // namespace webrtc
