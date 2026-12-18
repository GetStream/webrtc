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

#include <vector>

#include "api/video_codecs/sdp_video_format.h"
#include "sdk/android/generated_swcodecs_jni/SoftwareVideoDecoderFactory_jni.h"
#include "sdk/android/generated_swcodecs_jni/SoftwareVideoEncoderFactory_jni.h"
#include "sdk/android/native_api/jni/java_types.h"
#include "sdk/android/src/jni/video_codec_info.h"
#include "third_party/jni_zero/jni_zero.h"

namespace webrtc {
namespace jni {

static jlong JNI_SoftwareVideoDecoderFactory_CreateFactory(JNIEnv* env) {
  return 0;
}

jboolean JNI_SoftwareVideoDecoderFactory_IsSupported(
    JNIEnv* env,
    jlong j_factory,
    const jni_zero::JavaRef<jobject>& j_info) {
  return false;
}

jlong JNI_SoftwareVideoDecoderFactory_Create(
    JNIEnv* env,
    jlong j_factory,
    jlong j_webrtc_env_ref,
    const jni_zero::JavaRef<jobject>& j_info) {
  return 0;
}

static jni_zero::ScopedJavaLocalRef<jobject>
JNI_SoftwareVideoDecoderFactory_GetSupportedCodecs(JNIEnv* env,
                                                   jlong j_factory) {
  return NativeToJavaList(env, std::vector<SdpVideoFormat>(),
                          &jni::SdpVideoFormatToVideoCodecInfo);
}

static jlong JNI_SoftwareVideoEncoderFactory_CreateFactory(JNIEnv* env) {
  return 0;
}

jboolean JNI_SoftwareVideoEncoderFactory_IsSupported(
    JNIEnv* env,
    jlong j_factory,
    const jni_zero::JavaRef<jobject>& j_info) {
  return false;
}

jlong JNI_SoftwareVideoEncoderFactory_Create(
    JNIEnv* env,
    jlong j_factory,
    jlong j_webrtc_env_ref,
    const jni_zero::JavaRef<jobject>& j_info) {
  return 0;
}

static jni_zero::ScopedJavaLocalRef<jobject>
JNI_SoftwareVideoEncoderFactory_GetSupportedCodecs(JNIEnv* env,
                                                   jlong j_factory) {
  return NativeToJavaList(env, std::vector<SdpVideoFormat>(),
                          &jni::SdpVideoFormatToVideoCodecInfo);
}

}  // namespace jni
}  // namespace webrtc

DEFINE_JNI(SoftwareVideoDecoderFactory)
DEFINE_JNI(SoftwareVideoEncoderFactory)
