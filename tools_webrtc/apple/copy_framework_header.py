#!/usr/bin/env vpython3

#  Copyright (c) 2020 The WebRTC project authors. All Rights Reserved.
#
# Use of this source code is governed by a BSD-style license
# that can be found in the LICENSE file in the root of the source
# tree. An additional intellectual property rights grant can be found
# in the file PATENTS.  All contributing project authors may
# be found in the AUTHORS file in the root of the source tree.

import argparse
import re
import sys


def _ReplaceDoubleQuote(line):
  re_rtc_import = re.compile(r'(\s*)#import\s+"(\S+/|)(\w+\+|)RTC(\w+)\.h"(.*)',
                             re.DOTALL)
  match = re_rtc_import.match(line)
  if not match:
    return line

  return '%s#import <WebRTC/%sRTC%s.h>%s' % (match.group(1), match.group(3),
                                             match.group(4), match.group(5))


_AUDIO_ONLY_MACRO = 'STREAM_AUDIO_ONLY'
# The whole line: anything after the macro, apart from a comment, must raise.
_RE_AUDIO_ONLY_IF = re.compile(
    r'\s*#\s*if\s+(!?)\s*defined\(%s\)\s*(//.*|/\*.*\*/\s*)?$' %
    _AUDIO_ONLY_MACRO)
_RE_IF = re.compile(r'\s*#\s*if(def|ndef)?\b')
_RE_ELSE = re.compile(r'\s*#\s*else\b')
_RE_ENDIF = re.compile(r'\s*#\s*endif\b')


def _ResolveAudioOnly(lines, audio_only):
  """Evaluates the STREAM_AUDIO_ONLY conditionals.

  Apps that import the framework do not define STREAM_AUDIO_ONLY, so the
  installed headers must not depend on it. Only `#if defined(...)` and
  `#if !defined(...)` on the macro alone are supported.
  """
  result = []
  # One entry per open #if: None for a conditional that is left as it is,
  # otherwise whether the lines of the current branch are kept.
  stack = []
  for line in lines:
    keep = all(entry is not False for entry in stack)
    match = _RE_AUDIO_ONLY_IF.match(line)
    if match:
      stack.append(audio_only != bool(match.group(1)))
      continue
    if _RE_IF.match(line):
      if _AUDIO_ONLY_MACRO in line:
        raise ValueError('Unsupported use of %s: %s' %
                         (_AUDIO_ONLY_MACRO, line))
      stack.append(None)
    elif _RE_ELSE.match(line):
      if stack and stack[-1] is not None:
        stack[-1] = not stack[-1]
        continue
    elif _RE_ENDIF.match(line):
      if not stack:
        raise ValueError('Unbalanced #endif')
      if stack.pop() is not None:
        continue
    if keep:
      result.append(line)
  if stack:
    raise ValueError('Unbalanced #if')
  return result


def Process(input_file, output_file, audio_only=False):
  with open(input_file, 'rb') as fb:
    lines = fb.read().decode('UTF-8').splitlines()
  lines = _ResolveAudioOnly(lines, audio_only)
  with open(output_file, 'wb') as fw:
    for line in lines:
      fw.write(_ReplaceDoubleQuote(line).encode('UTF-8'))
      fw.write(b"\n")


def main():
  parser = argparse.ArgumentParser(
      description=
      "Copy headers of framework and replace double-quoted includes to" +
      " angle-bracketed respectively.")
  parser.add_argument('--input', help='Input header files to copy.', type=str)
  parser.add_argument('--output', help='Output file.', type=str)
  parser.add_argument('--audio-only',
                      help='Keep the STREAM_AUDIO_ONLY branches.',
                      action='store_true')
  parsed_args = parser.parse_args()
  return Process(parsed_args.input, parsed_args.output, parsed_args.audio_only)


if __name__ == '__main__':
  sys.exit(main())
