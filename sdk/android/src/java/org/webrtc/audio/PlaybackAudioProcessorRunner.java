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

import android.media.AudioTrack;
import androidx.annotation.Nullable;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import org.webrtc.Logging;
import org.webrtc.audio.JavaAudioDeviceModule.PlaybackAudioProcessor;

/** Owns processor failure state for one playback thread. */
final class PlaybackAudioProcessorRunner {
  private @Nullable PlaybackAudioProcessor processor;

  PlaybackAudioProcessorRunner(@Nullable PlaybackAudioProcessor processor) {
    this.processor = processor;
  }

  void process(AudioTrack track, ByteBuffer buffer, int sizeInBytes, boolean muted) {
    if (!muted && processor == null) {
      return;
    }
    final int position = buffer.position();
    final int limit = buffer.limit();
    final ByteOrder order = buffer.order();
    try {
      buffer.limit(sizeInBytes);
      buffer.position(0);
      buffer.order(ByteOrder.nativeOrder());
      if (muted) {
        silence(buffer, sizeInBytes);
      } else {
        processor.process(track, buffer, sizeInBytes);
      }
    } catch (Exception e) {
      // A processor may have partially changed the PCM or its buffer metadata. Never play it.
      processor = null;
      buffer.clear();
      silence(buffer, sizeInBytes);
      Logging.e("PlaybackAudioProcessor", "Processor disabled for this playback session", e);
    } finally {
      buffer.clear();
      buffer.limit(limit);
      buffer.position(position);
      buffer.order(order);
    }
  }

  private static void silence(ByteBuffer buffer, int sizeInBytes) {
    for (int i = 0; i < sizeInBytes; i++) {
      buffer.put(i, (byte) 0);
    }
  }
}
