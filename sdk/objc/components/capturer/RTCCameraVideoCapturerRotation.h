/*
 *  Copyright 2026 The WebRTC project authors. All Rights Reserved.
 *
 *  Use of this source code is governed by a BSD-style license
 *  that can be found in the LICENSE file in the root of the source
 *  tree. An additional intellectual property rights grant can be found
 *  in the file PATENTS.  All contributing project authors may
 *  be found in the AUTHORS file in the root of the source tree.
 */

// Internal helpers for RTCCameraVideoCapturer. Not a public header.
//
// On iOS 17+ the camera's rotation is read from an
// AVCaptureDeviceRotationCoordinator instead of being derived from the
// interface orientation, which is wrong on devices whose display is not in the
// same frame of reference as the camera (for example an unfolded foldable).

#import <AVFoundation/AVFoundation.h>

#import "base/RTCVideoFrame.h"

NS_ASSUME_NONNULL_BEGIN

/** Quarter turn to tag a frame with, given the coordinator's horizon-level
 *  capture angle and the angle already applied by the capture connection.
 *  Angles are in degrees; the result wraps into [0, 360).
 */
RTC_OBJC_TYPE(RTCVideoRotation)
    RTCCameraRotationFromAngles(CGFloat captureAngle, CGFloat connectionAngle);

/** Returns an AVCaptureDeviceRotationCoordinator for `device`, or nil when
 *  the platform, OS version or device type (external cameras) does not
 *  support it. The result is opaque so callers need no availability checks.
 */
id _Nullable RTCCameraRotationCoordinatorCreate(AVCaptureDevice *device);

/** Rotation for a frame delivered on `connection`: the coordinator's when it
 *  belongs to the frame's device, `fallback` otherwise.
 */
RTC_OBJC_TYPE(RTCVideoRotation)
    RTCCameraRotationForFrame(id _Nullable coordinator,
                              AVCaptureConnection *connection,
                              RTC_OBJC_TYPE(RTCVideoRotation) fallback);

NS_ASSUME_NONNULL_END
