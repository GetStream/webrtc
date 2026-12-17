/*
 *  Copyright 2026 The WebRTC project authors. All Rights Reserved.
 *
 *  Use of this source code is governed by a BSD-style license
 *  that can be found in the LICENSE file in the root of the source
 *  tree. An additional intellectual property rights grant can be found
 *  in the file PATENTS.  All contributing project authors may
 *  be found in the AUTHORS file in the root of the source tree.
 */

// Audio-only builds (stream_audio_only) link no software video codecs; these
// keep the JNI entry points so the Java API loads.
//
// A 0 handle is safe only because audio-only never creates a video codec (the
// null video engine). Natively, 0 means "a Java codec": wrapping one, as an app
// calling createNative itself would, aborts in getImplementationName().

#include <jni.h>

#include "sdk/android/generated_dav1d_jni/Dav1dDecoder_jni.h"

namespace webrtc {
namespace jni {

static jlong JNI_Dav1dDecoder_CreateDecoder(JNIEnv* jni) {
  return 0;
}

}  // namespace jni
}  // namespace webrtc

DEFINE_JNI(Dav1dDecoder)
