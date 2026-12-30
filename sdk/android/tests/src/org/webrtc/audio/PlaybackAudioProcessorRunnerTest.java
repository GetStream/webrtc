/*
 * Copyright 2026 The WebRTC project authors. All Rights Reserved.
 * Use of this source code is governed by a BSD-style license in the LICENSE file.
 */
package org.webrtc.audio;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertSame;
import static org.junit.Assert.fail;
import static org.mockito.Mockito.mock;

import android.media.AudioTrack;
import android.os.Build;
import androidx.test.runner.AndroidJUnit4;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.annotation.Config;
import org.webrtc.audio.JavaAudioDeviceModule.PlaybackAudioProcessor;

@RunWith(AndroidJUnit4.class)
@Config(manifest = Config.NONE, sdk = Build.VERSION_CODES.TIRAMISU)
public class PlaybackAudioProcessorRunnerTest {
  private final AudioTrack track = mock(AudioTrack.class);

  private ByteBuffer pcm() {
    ByteBuffer buffer = ByteBuffer.allocateDirect(12);
    for (int i = 0; i < buffer.capacity(); i++) {
      buffer.put(i, (byte) 7);
    }
    return buffer;
  }

  @Test
  public void builderInstallsOptionalProcessorOnAndroidOutput() {
    PlaybackAudioProcessor callback = (current, pcm, size) -> pcm.put(0, (byte) 42);
    JavaAudioDeviceModule module = JavaAudioDeviceModule.builder(
        org.robolectric.RuntimeEnvironment.getApplication())
        .setUseHardwareAcousticEchoCanceler(false)
        .setUseHardwareNoiseSuppressor(false)
        .setPlaybackAudioProcessor(callback)
        .createAudioDeviceModule();
    PlaybackAudioProcessor installed = org.robolectric.util.ReflectionHelpers.getField(
        module.audioOutput, "playbackAudioProcessor");
    ByteBuffer buffer = pcm();
    new PlaybackAudioProcessorRunner(installed).process(track, buffer, 8, false);
    assertEquals(42, buffer.get(0));
    module.release();
  }

  @Test
  public void absentProcessorLeavesPcmAndMetadataUnchanged() {
    ByteBuffer buffer = pcm();
    buffer.position(2);
    buffer.limit(10);
    new PlaybackAudioProcessorRunner(null).process(track, buffer, 8, false);
    assertEquals(7, buffer.get(0));
    assertEquals(2, buffer.position());
    assertEquals(10, buffer.limit());
    assertEquals(ByteOrder.BIG_ENDIAN, buffer.order());
  }

  @Test
  public void processorReceivesCurrentTrackAndBoundedNativePcmBeforeWrite() {
    ByteBuffer buffer = pcm();
    new PlaybackAudioProcessorRunner((current, pcm, size) -> {
      assertSame(track, current);
      assertSame(buffer, pcm);
      assertEquals(8, size);
      assertEquals(0, pcm.position());
      assertEquals(8, pcm.limit());
      assertEquals(ByteOrder.nativeOrder(), pcm.order());
      pcm.putShort(0, (short) 1234);
    }).process(track, buffer, 8, false);
    assertEquals(1234, buffer.duplicate().order(ByteOrder.nativeOrder()).getShort(0));
    assertEquals(7, buffer.get(8));
  }

  @Test
  public void restoresMetadataChangedByProcessor() {
    ByteBuffer buffer = pcm();
    buffer.position(2);
    buffer.limit(10);
    new PlaybackAudioProcessorRunner((current, pcm, size) -> {
      pcm.position(4);
      pcm.limit(6);
      pcm.order(ByteOrder.LITTLE_ENDIAN);
    }).process(track, buffer, 8, false);
    assertEquals(2, buffer.position());
    assertEquals(10, buffer.limit());
    assertEquals(ByteOrder.BIG_ENDIAN, buffer.order());
  }

  @Test
  public void muteBypassesProcessorAndSilencesOnlyValidBytes() {
    ByteBuffer buffer = pcm();
    new PlaybackAudioProcessorRunner((current, pcm, size) -> fail("Muted processor called"))
        .process(track, buffer, 8, true);
    for (int i = 0; i < 8; i++) {
      assertEquals(0, buffer.get(i));
    }
    assertEquals(7, buffer.get(8));
    assertEquals(0, buffer.position());
    assertEquals(12, buffer.limit());
  }

  @Test
  public void muteAlsoWorksWithoutProcessor() {
    ByteBuffer buffer = pcm();
    new PlaybackAudioProcessorRunner(null).process(track, buffer, 8, true);
    for (int i = 0; i < 8; i++) {
      assertEquals(0, buffer.get(i));
    }
  }

  @Test
  public void partialMutationAndExceptionSilenceFrameAndDisableProcessor() {
    ByteBuffer buffer = pcm();
    int[] calls = {0};
    PlaybackAudioProcessorRunner runner = new PlaybackAudioProcessorRunner((current, pcm, size) -> {
      calls[0]++;
      pcm.putShort(0, (short) 999);
      pcm.position(0);
      pcm.limit(1);
      throw new IllegalStateException("Failed after partial processing");
    });
    runner.process(track, buffer, 8, false);
    for (int i = 0; i < 8; i++) {
      assertEquals(0, buffer.get(i));
    }
    assertEquals(7, buffer.get(8));
    assertEquals(0, buffer.position());
    assertEquals(12, buffer.limit());
    assertEquals(ByteOrder.BIG_ENDIAN, buffer.order());
    buffer.put(0, (byte) 42);
    runner.process(track, buffer, 8, false);
    assertEquals(1, calls[0]);
    assertEquals(42, buffer.get(0));
  }

  @Test
  public void checkedExceptionFromKotlinAlsoDisablesProcessor() {
    ByteBuffer buffer = pcm();
    int[] calls = {0};
    PlaybackAudioProcessorRunner runner = new PlaybackAudioProcessorRunner((current, pcm, size) -> {
      calls[0]++;
      PlaybackAudioProcessorRunnerTest.<RuntimeException>throwUnchecked(
          new java.io.IOException("Kotlin callbacks can throw checked exceptions"));
    });
    runner.process(track, buffer, 8, false);
    assertEquals(0, buffer.get(0));
    runner.process(track, buffer, 8, false);
    assertEquals(1, calls[0]);
  }

  @SuppressWarnings("unchecked")
  private static <T extends Throwable> void throwUnchecked(Throwable exception) throws T {
    throw (T) exception;
  }

  @Test
  public void recreatedOutputPassesNewTrackAndBuffer() {
    AudioTrack next = mock(AudioTrack.class);
    ByteBuffer first = pcm();
    ByteBuffer second = pcm();
    int[] calls = {0};
    PlaybackAudioProcessorRunner runner = new PlaybackAudioProcessorRunner((current, pcm, size) -> {
      assertSame(calls[0] == 0 ? track : next, current);
      assertSame(calls[0] == 0 ? first : second, pcm);
      pcm.put(0, (byte) ++calls[0]);
    });
    runner.process(track, first, 8, false);
    runner.process(next, second, 4, false);
    assertEquals(1, first.get(0));
    assertEquals(2, second.get(0));
  }

  @Test
  public void newPlaybackSessionRetriesFailedProcessor() {
    int[] calls = {0};
    PlaybackAudioProcessor callback = (current, pcm, size) -> {
      calls[0]++;
      throw new IllegalStateException("Failure");
    };
    new PlaybackAudioProcessorRunner(callback).process(track, pcm(), 8, false);
    new PlaybackAudioProcessorRunner(callback).process(track, pcm(), 8, false);
    assertEquals(2, calls[0]);
  }

  @Test
  public void unmutingResumesProcessor() {
    int[] calls = {0};
    PlaybackAudioProcessorRunner runner = new PlaybackAudioProcessorRunner(
        (current, pcm, size) -> calls[0]++);
    runner.process(track, pcm(), 8, true);
    runner.process(track, pcm(), 8, false);
    assertEquals(1, calls[0]);
  }
}
