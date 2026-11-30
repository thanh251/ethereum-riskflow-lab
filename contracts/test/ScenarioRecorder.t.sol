// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

import {ScenarioRecorder} from "../contracts/ScenarioRecorder.sol";

contract RecorderCaller {
    function callRecorder(address recorder, bytes memory data) public returns (bool, bytes memory) {
        return recorder.call(data);
    }
}

contract ScenarioRecorderTest {
    bytes32 constant ID = keccak256("scenario");

    function assertRevert(ScenarioRecorder recorder, bytes memory data, bytes4 expected) internal {
        (bool success, bytes memory reason) = address(recorder).call(data);
        require(!success && reason.length >= 4 && bytes4(reason) == expected, "wrong revert");
    }

    function testLifecycleAndCounts() public {
        ScenarioRecorder r = new ScenarioRecorder();
        require(!r.started(ID) && !r.completed(ID), "not pending");
        assertRevert(r, abi.encodeCall(r.record, (ID, address(1), address(2), 1)), ScenarioRecorder.ScenarioNotStarted.selector);
        assertRevert(r, abi.encodeCall(r.complete, (ID)), ScenarioRecorder.ScenarioNotStarted.selector);
        r.start(ID, bytes32("config"));
        require(r.started(ID) && !r.completed(ID), "not running");
        assertRevert(r, abi.encodeCall(r.start, (ID, bytes32(0))), ScenarioRecorder.ScenarioAlreadyStarted.selector);
        r.record(ID, address(1), address(2), 1);
        r.record(ID, address(2), address(3), 2);
        r.complete(ID);
        require(r.started(ID) && r.completed(ID), "not completed");
        assertRevert(r, abi.encodeCall(r.record, (ID, address(1), address(2), 1)), ScenarioRecorder.ScenarioAlreadyCompleted.selector);
        assertRevert(r, abi.encodeCall(r.complete, (ID)), ScenarioRecorder.ScenarioAlreadyCompleted.selector);
        assertRevert(r, abi.encodeCall(r.start, (ID, bytes32(0))), ScenarioRecorder.ScenarioAlreadyStarted.selector);
        require(r.transferCount(ID) == 2, "rejected calls changed count");
        bytes32 other = keccak256("other");
        r.start(other, bytes32(0));
        r.complete(other); // Empty scenarios may complete once.
        require(r.completed(other) && r.transferCount(other) == 0, "scenario isolation");
    }

    function testAdminForEveryTransition() public {
        ScenarioRecorder r = new ScenarioRecorder();
        RecorderCaller caller = new RecorderCaller();
        require(r.admin() == address(this), "wrong admin");
        assertUnauthorized(caller, r, abi.encodeCall(r.start, (ID, bytes32(0))));
        assertUnauthorized(caller, r, abi.encodeCall(r.record, (ID, address(1), address(2), 1)));
        assertUnauthorized(caller, r, abi.encodeCall(r.complete, (ID)));
        require(!r.started(ID), "unauthorized start changed state");
        r.start(ID, bytes32(0));
        assertUnauthorized(caller, r, abi.encodeCall(r.record, (ID, address(1), address(2), 1)));
        assertUnauthorized(caller, r, abi.encodeCall(r.complete, (ID)));
        require(!r.completed(ID) && r.transferCount(ID) == 0, "unauthorized transition");
        r.complete(ID);
        assertUnauthorized(caller, r, abi.encodeCall(r.start, (ID, bytes32(0))));
    }

    function assertUnauthorized(RecorderCaller caller, ScenarioRecorder r, bytes memory data) internal {
        (bool success, bytes memory reason) = caller.callRecorder(address(r), data);
        require(!success && bytes4(reason) == ScenarioRecorder.NotAdmin.selector, "admin check missing");
    }
}
