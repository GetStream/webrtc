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

#include <string>
#include <vector>

#include "sdk/android/generated_libaom_av1_encoder_jni/LibaomAv1Encoder_jni.h"
#include "sdk/android/native_api/jni/java_types.h"

namespace webrtc {
namespace jni {

jlong JNI_LibaomAv1Encoder_Create(JNIEnv* jni, jlong j_webrtc_env_ref) {
  return 0;
}

static  webrtc::ScopedJavaLocalRef<jobject> JNI_LibaomAv1Encoder_GetSupportedScalabilityModes(JNIEnv* jni) {
  return NativeToJavaStringArray(jni, std::vector<std::string>());
}

}  // namespace jni
}  // namespace webrtc

DEFINE_JNI(LibaomAv1Encoder)
