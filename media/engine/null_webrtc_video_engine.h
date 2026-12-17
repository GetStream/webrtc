/*
 *  Copyright 2026 The WebRTC project authors. All Rights Reserved.
 *
 *  Use of this source code is governed by a BSD-style license
 *  that can be found in the LICENSE file in the root of the source
 *  tree. An additional intellectual property rights grant can be found
 *  in the file PATENTS.  All contributing project authors may
 *  be found in the AUTHORS file in the root of the source tree.
 */

#ifndef MEDIA_ENGINE_NULL_WEBRTC_VIDEO_ENGINE_H_
#define MEDIA_ENGINE_NULL_WEBRTC_VIDEO_ENGINE_H_

#include <cstdint>
#include <memory>
#include <vector>

#include "absl/functional/any_invocable.h"
#include "api/crypto/crypto_options.h"
#include "api/environment/environment.h"
#include "api/field_trials_view.h"
#include "api/rtp_packet_infos.h"
#include "api/rtp_parameters.h"
#include "api/units/timestamp.h"
#include "api/video/video_bitrate_allocator_factory.h"
#include "api/video_codecs/sdp_video_format.h"
#include "api/video_codecs/video_decoder_factory.h"
#include "api/video_codecs/video_encoder_factory.h"
#include "media/base/codec.h"
#include "media/base/media_channel.h"
#include "media/base/media_config.h"
#include "media/base/media_engine.h"

namespace webrtc {

class Call;

// STREAM-CUSTOM: video engine for audio-only builds (stream_audio_only).
// It supports no codecs, so video is never offered, a remote video section
// is rejected, and no video channel is ever created.
class NullWebRtcVideoEngine : public VideoEngineInterface {
 public:
  std::vector<Codec> LegacySendCodecs() const override { return {}; }
  std::vector<Codec> LegacyRecvCodecs() const override { return {}; }
  std::vector<Codec> LegacySendCodecs(bool /* include_rtx */) const override {
    return {};
  }
  std::vector<Codec> LegacyRecvCodecs(bool /* include_rtx */) const override {
    return {};
  }

  std::vector<RtpHeaderExtensionCapability> GetRtpHeaderExtensions(
      const FieldTrialsView* /* field_trials */) const override {
    return {};
  }

  VideoEncoderFactory* encoder_factory() const override { return nullptr; }
  VideoDecoderFactory* decoder_factory() const override { return nullptr; }

  std::vector<SdpVideoFormat> GetSupportedFormats(
      bool /* is_decoder */) const override {
    return {};
  }

  std::unique_ptr<VideoMediaSendChannelInterface> CreateSendChannel(
      const Environment& /* env */,
      Call* /* call */,
      const MediaConfig& /* config */,
      const VideoOptions& /* options */,
      const CryptoOptions& /* crypto_options */,
      VideoBitrateAllocatorFactory* /* video_bitrate_allocator_factory */,
      VideoMediaSendChannelInterface::EncoderSwitchRequestCallback
      /* video_encoder_switch_request_callback */,
      absl::AnyInvocable<void()> /* parameters_changed_callback */) override {
    return nullptr;
  }

  std::unique_ptr<VideoMediaReceiveChannelInterface> CreateReceiveChannel(
      const Environment& /* env */,
      Call* /* call */,
      const MediaConfig& /* config */,
      const CryptoOptions& /* crypto_options */,
      absl::AnyInvocable<void(uint32_t)> /* on_first_packet */,
      absl::AnyInvocable<void(uint32_t, const RtpPacketInfos&, Timestamp) const>
      /* on_frame_delivered_callback */) override {
    return nullptr;
  }
};

}  // namespace webrtc

#endif  // MEDIA_ENGINE_NULL_WEBRTC_VIDEO_ENGINE_H_
