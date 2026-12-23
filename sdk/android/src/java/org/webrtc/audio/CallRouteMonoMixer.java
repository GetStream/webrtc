/*
 *  Copyright 2026 The WebRTC project authors. All Rights Reserved.
 *
 *  Use of this source code is governed by a BSD-style license
 *  that can be found in the LICENSE file in the root of the source
 *  tree. An additional intellectual property rights grant can be found
 *  in the file PATENTS.  All contributing project authors may
 *  be found in the AUTHORS file in the root of the source tree.
 */

package org.webrtc.audio;

import android.media.AudioDeviceInfo;
import android.media.AudioManager;
import android.media.AudioTrack;
import android.os.Build;
import androidx.annotation.Nullable;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.ShortBuffer;
import org.webrtc.Logging;

/**
 * Mixes left and right into both channels while the call plays on the phone's voice call path.
 *
 * <p>Why this is needed: with stereo output (`setUseStereoOutput(true)`) we hand Android two
 * channels and expect it to mix them where the output is mono. Some phones do not mix on their
 * voice call path. They play the left channel and drop the right one, so a remote participant who
 * is only in the right channel is silent (seen on a Galaxy S21 Ultra with Android 15). The voice
 * call path is:
 * <ul>
 *   <li>a Bluetooth headset's call link (SCO), which is mono;
 *   <li>the phone's own speaker and earpiece in MODE_IN_COMMUNICATION.
 * </ul>
 * With mono output (WebRTC's default) this can't happen, because WebRTC mixes the channels before
 * Android gets them. But the channel count is fixed when the audio device module is created, and
 * the output can change at any time during a call: a headset is connected, the speaker is picked,
 * the audio mode changes. So the output stays stereo, and the samples are mixed here only while
 * they play on one of these outputs. Everywhere else, such as Bluetooth media (A2DP) or the
 * speaker in MODE_NORMAL, real stereo is kept.
 *
 * <p>This applies to every phone, because an app can't find out whether a phone drops the channel.
 * SCO is mono, so mixing for it loses nothing. A phone that does play stereo on its speaker in
 * MODE_IN_COMMUNICATION plays the mix instead; use MODE_NORMAL for stereo there. Before Android 6
 * the output can't be looked up, so nothing is mixed.
 *
 * <p>Only used on the playback thread.
 */
class CallRouteMonoMixer {
  private static final String TAG = "CallRouteMonoMixer";

  // Look up the output once per 10 buffers (100 ms), not for every buffer: reading the audio mode
  // can be a call to another process.
  private static final int BUFFERS_PER_ROUTE_CHECK = 10;

  private final AudioManager audioManager;
  // 16-bit samples of the playback buffer: left, right, left, right...
  private final ShortBuffer samples;
  private int buffersUntilRouteCheck;
  private boolean mixing;

  /** `playbackBuffer` is the buffer that is written to the AudioTrack, at position 0. */
  CallRouteMonoMixer(AudioManager audioManager, ByteBuffer playbackBuffer) {
    this.audioManager = audioManager;
    this.samples = playbackBuffer.duplicate().order(ByteOrder.nativeOrder()).asShortBuffer();
  }

  /** Call after the buffer is filled and before it is written to `audioTrack`. */
  void maybeMixToMono(AudioTrack audioTrack) {
    // getRoutedDevice() was added in Android 6 (M).
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.M || audioTrack.getChannelCount() != 2) {
      return;
    }
    if (buffersUntilRouteCheck == 0) {
      buffersUntilRouteCheck = BUFFERS_PER_ROUTE_CHECK;
      final boolean onCallPath = isVoiceCallPath(audioTrack.getRoutedDevice());
      if (onCallPath != mixing) {
        Logging.d(TAG, "Mix left and right into both channels: " + onCallPath);
        mixing = onCallPath;
      }
    }
    buffersUntilRouteCheck--;
    if (mixing) {
      mixToMono();
    }
  }

  private boolean isVoiceCallPath(@Nullable AudioDeviceInfo device) {
    if (device == null) {
      return false;
    }
    switch (device.getType()) {
      case AudioDeviceInfo.TYPE_BLUETOOTH_SCO:
        return true;
      case AudioDeviceInfo.TYPE_BUILTIN_SPEAKER:
      case AudioDeviceInfo.TYPE_BUILTIN_EARPIECE:
        return audioManager.getMode() == AudioManager.MODE_IN_COMMUNICATION;
      default:
        return false;
    }
  }

  private void mixToMono() {
    for (int i = 0; i + 1 < samples.limit(); i += 2) {
      final short mixed = (short) ((samples.get(i) + samples.get(i + 1)) / 2);
      samples.put(i, mixed);
      samples.put(i + 1, mixed);
    }
  }
}
