/*
 *  Copyright 2026 The WebRTC project authors. All Rights Reserved.
 *
 *  Use of this source code is governed by a BSD-style license
 *  that can be found in the LICENSE file in the root of the source
 *  tree. An additional intellectual property rights grant can be found
 *  in the file PATENTS.  All contributing project authors may
 *  be found in the AUTHORS file in the root of the source tree.
 */

#import <OCMock/OCMock.h>
#import <XCTest/XCTest.h>

#import "components/capturer/RTCCameraVideoCapturerRotation.h"

@interface RTCCameraVideoCapturerRotationTests : XCTestCase
@end

@implementation RTCCameraVideoCapturerRotationTests

- (void)testRotationFromAngles {
  // {capture angle, connection angle, expected rotation}
  const double cases[][3] = {
      {90, 0, 90},
      {0, 270, 90},
      {180, 0, 180},
      {0, 180, 180},
      {270, 0, 270},
      {0, 0, 0},
      {89.6, 0, 90},   // Rounds to the nearest quarter turn.
      {0, 90, 270},    // Negative differences wrap.
      {90, 180, 270},
      {0, 360, 0},
  };
  for (size_t i = 0; i < sizeof(cases) / sizeof(cases[0]); i++) {
    XCTAssertEqual(RTCCameraRotationFromAngles(cases[i][0], cases[i][1]),
                   (RTC_OBJC_TYPE(RTCVideoRotation))cases[i][2],
                   @"capture %g, connection %g", cases[i][0], cases[i][1]);
  }
}

- (void)testRotationForFrameUsesCoordinatorOfFrameDevice {
  if (@available(iOS 17.0, *)) {
    id device = OCMClassMock([AVCaptureDevice class]);
    id otherDevice = OCMClassMock([AVCaptureDevice class]);
    id coordinator = OCMClassMock([AVCaptureDeviceRotationCoordinator class]);
    OCMStub([coordinator device]).andReturn(device);
    OCMStub([coordinator videoRotationAngleForHorizonLevelCapture])
        .andReturn((CGFloat)270);

    id input = OCMClassMock([AVCaptureDeviceInput class]);
    id port = OCMClassMock([AVCaptureInputPort class]);
    OCMStub([port input]).andReturn(input);
    id connection = OCMClassMock([AVCaptureConnection class]);
    OCMStub([connection inputPorts]).andReturn(@[ port ]);
    OCMStub([connection videoRotationAngle]).andReturn((CGFloat)180);

    // Frame from the coordinator's device: coordinator minus connection.
    OCMStub([input device]).andReturn(device);
    XCTAssertEqual(
        RTCCameraRotationForFrame(
            coordinator, connection, RTC_OBJC_TYPE(RTCVideoRotation_0)),
        RTC_OBJC_TYPE(RTCVideoRotation_90));

    // No coordinator: the fallback.
    XCTAssertEqual(
        RTCCameraRotationForFrame(
            nil, connection, RTC_OBJC_TYPE(RTCVideoRotation_270)),
        RTC_OBJC_TYPE(RTCVideoRotation_270));

    // Late frame from another camera: the fallback.
    id otherInput = OCMClassMock([AVCaptureDeviceInput class]);
    OCMStub([otherInput device]).andReturn(otherDevice);
    id otherPort = OCMClassMock([AVCaptureInputPort class]);
    OCMStub([otherPort input]).andReturn(otherInput);
    id otherConnection = OCMClassMock([AVCaptureConnection class]);
    OCMStub([otherConnection inputPorts]).andReturn(@[ otherPort ]);
    XCTAssertEqual(
        RTCCameraRotationForFrame(
            coordinator, otherConnection, RTC_OBJC_TYPE(RTCVideoRotation_270)),
        RTC_OBJC_TYPE(RTCVideoRotation_270));
  } else {
    XCTSkip(@"AVCaptureDeviceRotationCoordinator needs iOS 17.");
  }
}

@end
