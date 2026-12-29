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
#ifndef API_CRYPTO_FRAME_CRYPTO_SFU_MARKER_H_
#define API_CRYPTO_FRAME_CRYPTO_SFU_MARKER_H_

#include <cstdint>

#include "api/array_view.h"
#include "api/crypto/frame_crypto_transformer.h"

namespace webrtc {

// On an encrypted call the SFU still sends a few frames it makes itself:
// Opus silence when a track is muted or closed, and a blank VP8 or H.264 key
// frame when a video track is closed. It has no keys, so they arrive without
// the trailer. A receiver that was given a marker recognises them by it:
//
//   [SFU-made payload][marker]
//
// The marker only says where the frame claims to come from. It does not
// authenticate the frame: other people in the call can learn it. So a marked
// frame is decoded only when its payload is one of the fixed frames below.

// True if `marker` is not empty and `frame` ends with it. The marker is opaque
// bytes of any length. The SFU makes it unmistakable: 16 random bytes per call,
// and never ending with the trailer magic. A marker that breaks this could
// match encrypted frames, and those would be dropped.
bool EndsWithSfuFrameMarker(ArrayView<const uint8_t> frame,
                            ArrayView<const uint8_t> marker);

// True if `payload` (without the marker) is exactly one of the frames an SFU
// makes: the 80-byte Opus silence frame for audio, the 8x8 VP8 or the 2x2
// H.264 key frame for video. H.264 is compared per NAL unit, so start codes
// may be 3 or 4 bytes long.
bool IsKnownSfuFrame(ArrayView<const uint8_t> payload,
                     FrameCryptorTransformer::MediaType media_type);

}  // namespace webrtc

#endif  // API_CRYPTO_FRAME_CRYPTO_SFU_MARKER_H_
