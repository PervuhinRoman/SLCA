#!/usr/bin/env python3
"""Publish pytest JUnit XML as TeamCity test service messages."""
import sys
import xml.etree.ElementTree as ET


def escape(value: str) -> str:
    return (value.replace("|", "||").replace("'", "|'")
            .replace("[", "|[").replace("]", "|]")
            .replace("\n", "|n").replace("\r", "|r"))


root = ET.parse(sys.argv[1]).getroot()
print("##teamcity[testSuiteStarted name='pytest']")
for case in root.iter("testcase"):
    name = f"{case.get('classname', '')}.{case.get('name', '')}".lstrip(".")
    duration = int(float(case.get("time", "0")) * 1000)
    print(f"##teamcity[testStarted name='{escape(name)}' captureStandardOutput='false']")
    failure = case.find("failure")
    if failure is not None:
        message = failure.get("message", "test failed")
        details = failure.text or ""
        print(f"##teamcity[testFailed name='{escape(name)}' "
              f"message='{escape(message)}' details='{escape(details)}']")
    skipped = case.find("skipped")
    if skipped is not None:
        print(f"##teamcity[testIgnored name='{escape(name)}' "
              f"message='{escape(skipped.get('message', 'skipped'))}']")
    print(f"##teamcity[testFinished name='{escape(name)}' duration='{duration}']")
print("##teamcity[testSuiteFinished name='pytest']")
