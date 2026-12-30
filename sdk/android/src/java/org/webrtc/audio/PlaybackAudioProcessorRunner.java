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
import java.nio.Buffer;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import org.webrtc.Logging;
import org.webrtc.audio.JavaAudioDeviceModule.PlaybackAudioProcessor;

/** Owns processor failure state for one playback thread. */
final class PlaybackAudioProcessorRunner {
  private @Nullable PlaybackAudioProcessor processor;
  private final byte[] emptyBytes;

  PlaybackAudioProcessorRunner(@Nullable PlaybackAudioProcessor processor, int bufferCapacity) {
    this.processor = processor;
    emptyBytes = new byte[Math.max(1, bufferCapacity)];
  }

  void process(AudioTrack track, ByteBuffer buffer, int sizeInBytes, boolean muted) {
    if (!muted && processor == null) {
      return;
    }
    // Use Buffer setters: JDK 9 added covariant ByteBuffer methods absent on older Android.
    final Buffer state = buffer;
    final int position = state.position();
    final int limit = state.limit();
    final ByteOrder order = buffer.order();
    try {
      state.limit(sizeInBytes);
      state.position(0);
      buffer.order(ByteOrder.nativeOrder());
      if (muted) {
        silence(buffer, sizeInBytes);
      } else {
        processor.process(track, buffer, sizeInBytes);
      }
    } catch (Exception e) {
      // A processor may have partially changed the PCM or its buffer metadata. Never play it.
      processor = null;
      state.clear();
      silence(buffer, sizeInBytes);
      Logging.e("PlaybackAudioProcessor", "Processor disabled for this playback session", e);
    } finally {
      state.clear();
      state.limit(limit);
      state.position(position);
      buffer.order(order);
    }
  }

  private void silence(ByteBuffer buffer, int sizeInBytes) {
    // The normal playback size takes one bulk copy. A larger current buffer reuses the same
    // zero block in chunks, without allocating or depending on the construction capacity.
    ((Buffer) buffer).position(0);
    for (int remaining = sizeInBytes; remaining > 0;) {
      int count = Math.min(remaining, emptyBytes.length);
      buffer.put(emptyBytes, 0, count);
      remaining -= count;
    }
  }
}
