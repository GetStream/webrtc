// Audio-only builds (stream_audio_only) link no software video codecs; these
// keep the JNI entry points so the Java API loads.
//
// A 0 handle is safe only because audio-only never creates a video codec (the
// null video engine). Natively, 0 means "a Java codec": wrapping one, as an app
// calling createNative itself would, aborts in getImplementationName().

#include <jni.h>

#include <vector>

#include "api/video_codecs/sdp_video_format.h"
#include "extensions/android/simulcast/src/simulcast_video_encoder.h"
#include "extensions/android/simulcast/src/simulcast_video_encoder_factory.h"
#include "sdk/android/native_api/jni/java_types.h"
#include "sdk/android/src/jni/video_codec_info.h"

using namespace webrtc;
using namespace webrtc::jni;

#ifdef __cplusplus
extern "C" {
#endif

JNIEXPORT jlong JNICALL Java_org_webrtc_SimulcastVideoEncoder_nativeCreateEncoder(JNIEnv *env, jclass klass, jlong webrtcEnvRef, jobject primary, jobject fallback, jobject info) {
    return 0;
}

JNIEXPORT jobject JNICALL Java_org_webrtc_SimulcastVideoEncoderFactory_nativeVP9Codecs
  (JNIEnv *env, jclass klass) {
    std::vector<SdpVideoFormat> formats;
    return NativeToJavaList(env, formats, &SdpVideoFormatToVideoCodecInfo).Release();
}

JNIEXPORT jobject JNICALL Java_org_webrtc_SimulcastVideoEncoderFactory_nativeAV1Codec
  (JNIEnv *env, jclass klass) {
    return nullptr;
}

#ifdef __cplusplus
}
#endif
