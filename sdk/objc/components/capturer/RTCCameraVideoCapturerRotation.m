/*
 *  Copyright 2026 The WebRTC project authors. All Rights Reserved.
 *
 *  Use of this source code is governed by a BSD-style license
 *  that can be found in the LICENSE file in the root of the source
 *  tree. An additional intellectual property rights grant can be found
 *  in the file PATENTS.  All contributing project authors may
 *  be found in the AUTHORS file in the root of the source tree.
 */

#import "RTCCameraVideoCapturerRotation.h"

#import <TargetConditionals.h>

// The interface orientation table in RTCCameraVideoCapturer stays the
// fallback everywhere else.
#define RTC_CAMERA_ROTATION_COORDINATOR                   \
  (TARGET_OS_IPHONE && !TARGET_OS_MACCATALYST && !TARGET_OS_VISION && \
   !TARGET_OS_TV)

RTC_OBJC_TYPE(RTCVideoRotation)
RTCCameraRotationFromAngles(CGFloat captureAngle, CGFloat connectionAngle) {
  long quarter = lround((captureAngle - connectionAngle) / 90.0);
  return (RTC_OBJC_TYPE(RTCVideoRotation))(((quarter % 4 + 4) % 4) * 90);
}

id RTCCameraRotationCoordinatorCreate(AVCaptureDevice *device) {
#if RTC_CAMERA_ROTATION_COORDINATOR
  // External cameras report no usable pose.
  if (@available(iOS 17.0, *)) {
    if (![device.deviceType isEqualToString:AVCaptureDeviceTypeExternal]) {
      return [[AVCaptureDeviceRotationCoordinator alloc] initWithDevice:device
                                                           previewLayer:nil];
    }
  }
#endif
  return nil;
}

RTC_OBJC_TYPE(RTCVideoRotation)
RTCCameraRotationForFrame(id coordinator,
                          AVCaptureConnection *connection,
                          RTC_OBJC_TYPE(RTCVideoRotation) fallback) {
#if RTC_CAMERA_ROTATION_COORDINATOR
  if (@available(iOS 17.0, *)) {
    AVCaptureDeviceRotationCoordinator *rotationCoordinator = coordinator;
    if (rotationCoordinator == nil) {
      return fallback;
    }
    AVCaptureInput *input = connection.inputPorts.firstObject.input;
    // A late frame from the previous camera keeps the fallback.
    if ([input isKindOfClass:[AVCaptureDeviceInput class]] &&
        [rotationCoordinator.device
            isEqual:((AVCaptureDeviceInput *)input).device]) {
      // The coordinator's angle is relative to the unrotated sensor, so take
      // off what the connection has already applied to the buffer. AVFoundation
      // defaults that to 180 for side-mounted front cameras on recent iPads.
      return RTCCameraRotationFromAngles(
          rotationCoordinator.videoRotationAngleForHorizonLevelCapture,
          connection.videoRotationAngle);
    }
  }
#endif
  return fallback;
}
