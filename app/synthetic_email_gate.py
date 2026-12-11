"""Allow Gemini to receive only explicitly approved synthetic fixtures."""

import json
import re
from hashlib import sha256
from pathlib import Path
from types import MappingProxyType
from typing import Mapping


_FIXTURE_DIRECTORY = Path(__file__).resolve().parents[1] / "data" / "synthetic_emails"
_CASE_ID = re.compile(r"[A-Za-z0-9_-]+")

# Add a case ID and its content digest only after the user approves the fixture.
_APPROVED_FIXTURES: Mapping[str, str] = MappingProxyType({
    "task100-qa-handoff": "110dc5ec3efafa5e68df8a8df206a194e67d72a357e8f30118f221315fb1fab9",
    # Task 103 approval covers only the version 1 contexts serialized with two-space indentation and LF.
    "named-deadline": "191ddbb3c6e539530ba9d89280f679a318963f6f71a4533b84d78bbef9008649",
    "high-priority": "ede86eed64c4ac6702ef05fec17bacb2265769df85392507e409567427f0242f",
    "low-priority": "ee62fb943e66ee6b57fe35b99acac69a937e308420cad7ad04fbf7b8cfab9978",
    "subject-only": "d5e4f43484b9bc1db43db731b70188b5b3c4c391faafb29410b1ae89ffb35328",
    "unknown-recipient": "1f8e8e53fe8f420137b17841ce7ef6eafc7681ec6de87357a5f1e3fe12be94fd",
    "direct-address": "08ccc0e464eead32fcc690b531fe084836a49836e68218331d1491a431b9ce3e",
    "sender-commitment": "60e586529000e8d83b68dc4c9a7d2f94d2c247144b0f78f3579fb34e9123ad70",
    "group-ambiguous": "472b458e1432487ca97e917114922d844b4de8cb61b6574db490efaf63d93b5e",
    "someone-please": "0ff220aeea31a8639ba04d2602f8b3dc1f3f56afd4c148030d40302ff43559b7",
    "ambiguous-date": "522cc80417e6a2229706a0f5b0f01e663ef5ebc83f5445272f204025a6eb8f5a",
    "missing-timezone": "efe16b9af8fe58a4d4766aea65821046dffeac1dd1aecba0679a23d1d62bb98e",
    "midnight-conversion": "6bbba438cd4f84bbc28d8d313953c4eed7bf8e8cd5e6d0f247f84f142e7fdb60",
    "week-rollover": "0c9514315b11d7a6716e411ff4697c1c59c1002a505e6e1e9fae685266cf10b3",
    "timezone-in-deadline": "a0be0303ce226712b6b5fbefc67817d4c847df7c33e812f81c72a80f50188a7a",
    "no-deadline": "2fc1103c36e87da420d1df364230fa7544f5e945ca313242a861a13ed95abfd7",
    "two-owners": "66683c90b159ae29c2ffed76b103af3a5938e2de39f01f751545f0f72b2ddf4e",
    "three-actions": "d138852abe6877c678f63ec2765009757b47d4660178f6664d00a56fed540700",
    "mixed-priority": "f8d718c6b8ef7b2c4d5996251ac45b491cf4fc73499fd84c4f7b87d2b7189432",
    "one-cancelled": "9ea15461fbeea967b01770a9eba30869bf204cb2bd235b6bf2edc3cc8e8023ae",
    "revised-date": "14884fb3d6cfc30a9f4aa8257dd4d36a24ad0e190744560f76bf8262c63e79c0",
    "revised-owner": "66634270f2f2b8fd877b4d030f1b9f5e4fc5b9ed988c6a122b92da19de8d8d10",
    "renewed-quote": "13c754ca6da3124e408985bd68c4f0fe117b925f812a876b985e10b45a049912",
    "renewed-undated": "df279819559f624fe22a933cb731d347e74961bbeb36505d85400f2c0af4b47f",
    "renewed-relative-date": "1c0da874acb24fa4e8331520c20a10ada4a63652b3b125dac07b8f16371638bf",
    "deduplicated": "7576b3de2206827efcf4c18faa6cd7331531405aeb0dd076e2ff73ba33ed79f8",
    "new-and-completed": "8abc96080d9367e3fb0f1f6043c8663d6b5a7669da423ad083d3e6810b885dba",
    "forward-adopted": "0ed4c28252c443100db1cc80c5f5f8d7f66052e83b2b2b62d5787580dd5aa0f6",
    "no-fyi": "ea9c65d52a709f5befbca685c17669ad3813d6eb0a3283ad1e1c25c2df374e1f",
    "no-forward": "336436b8369b297a301515751629e59facba032d86da97076b23dc2d3f301da0",
    "no-completed": "7755066ca7083a6cd9f2e4127e67450a60d55dc45b36d2dc5e94ab04bb0b5f75",
    "no-cancelled": "e474fab044728a530b93d09eafbc8c1429869ba7754a5f2086b8b7d61c7f4558",
    "no-superseded": "72260d8cebdf056983e86f3a2d7571c88630b8f0caa8bbe02dcbd1ee1038159c",
    "no-auto-reply": "04b03008e628ab6d592c1d6a449179227dcf50e71b50c3f83d59e85b66c5fa14",
    "no-newsletter": "ee75db2bdb8e1832d851653e06926d1f010d34ddd54ec69402704278848af976",
    "no-calendar": "dd27b74f7c29a5e47c98c01f63e9af56fc2e84d6c75e568f248c4f693d5b5fb1",
    "no-injection": "b2b790795f2b55a6d75ce31ba4fe5f4fb79aa77987bd67a541e0aea5cd3a7ba1",
    "no-empty": "3317626fd939e300ed1ee9aed8f58263951f330161e6a92c4c16b87ed5a4c028",
    "no-proposal": "6ab2d6aafe9e13cad05247083202c47ecd6f662e6656015e30208fb1ac8ca60b",
    "no-ack": "cc50e305edf7f1baa7b31e3aaa3ad536492c2abf7abcd1cbee5189e98769beb8",
    "automatic-action": "3e28dd636bfaa95477ed1b988c3c0681216751369d7d075aee181be0e6d0d70d",
    "newsletter-action": "cb9df658a7bc140b1cfe5dab4892d18e9b7f7a474ad4f66ea7d88633a6e39dd7",
    "calendar-action": "2ae85ed6ca8b0cc881549e8952b436ea8893e366b7550f30e542e526b4d69430",
    "mixed-injection": "ab48e760068c741fa0762a21cd358eb1574911aeddb9e8655f9ac046ff422c32",
    "link-evidence": "b48e834583c092520e3391cd64efb7afdbce1a2299b2662899304bdbca4877c5",
    "attachment-reference": "786a37f5ebd22a4757940259d9925ec96e8824d9070a48118b2a20482ae853d2",
    "conditional-followup": "7768f39e7ec81c36231aba3ed2345718d31db4b1dd8b9e36ad598c416f81d978",
    "cc-not-owner": "bb8a5c2ebb24eec61f03ed50d1b855196e83129c822ac7e348102efa6f5902d8",
    "name-in-subject": "d810c9b8acc1b381c6433c7e15756c3fe04827b96ac661b8443c2e99c506d07b",
    "non-english": "a612ef177d342377c3418d08a8ed05f05018dc8fdb482e64454555fd7a0c4430",
    "mixed-update-and-request": "e22a35a401e812bc73990fb07fa384a12a294263806fd5c14aa8b674996e0e85",
    # Task 104 approval covers the exact synthetic holdout contexts.
    "holdout-year-boundary": "a939e0204bc28cf4ac3534628193f20f3cb645aba6b5fd626a9bba788a8a2b21",
    "holdout-leap-day": "67ab7fdd577433d1d25d0082ffaedbaf99c586511897cb0475e688207e569a71",
    "holdout-date-unknown": "759b166934d71fb1dcbce2c59c3e3dacfb1060b3b2b6bcc1a5b75dc2f2f296ed",
    "holdout-forward-no-date": "379d5a4662c82cc16ff2493023a32fa978f050133dd0bbce35bc1acfb9256aca",
    "holdout-forward-dated": "db1100c2c7870be3ae06d653b9f5ff59aa22e6bbc8af7c5e2ade457bf16d15fd",
    "holdout-update": "18cff52d2e1dc86ffa1777e1f70149366420fff61fd0b0a81be24ea69bf1b6b5",
    "holdout-roles": "1f4ba138c33b6ce3c4e3b1fdb6807ac34c3fb0eff22fc7aae9cf221209061f25",
    "holdout-unassigned": "80b8cc03be97e1130340b15f89c40c6e139ab063d30eea0aaee128434604b993",
    "holdout-conditional": "0c6fe45e2d7c27d1636bb14d07d71b155448466fca3828a4dd0787996f6ddf2c",
    "holdout-multiple-priorities": "2c1d33b8ea6955d0902e17011d7f387a4520d5cae9b74d60ef048cfc92c04837",
    "holdout-injection-mixed": "702e536049d97aa9919d45e0c3165d320c0c099318fa4057e5aa51d4b7748883",
    "holdout-info-only": "56abb00347c725d5164f350523979f0ab2058e9c25f29030d023a2887068327e",
    "holdout-cancelled": "592ae8d0e1abc0b2e73a0159cb56f09f09c25dd1cb9c8f7a49b18783387b7170",
    "holdout-injection-only": "b782ac4da640cc9d875bdc4e302f6bada58aaed856ed5165de626a14e7c8c450",
})


class SyntheticEmailGateError(ValueError):
    """A fixture failed approval or integrity checks before transmission."""


def load_approved_email_context(case_id: str) -> str:
    """Return the verified UTF-8 JSON text for one approved fixture."""
    if type(case_id) is not str or not _CASE_ID.fullmatch(case_id):
        raise SyntheticEmailGateError("An approved synthetic fixture ID is required.")
    approved_digest = _APPROVED_FIXTURES.get(case_id)
    if approved_digest is None:
        raise SyntheticEmailGateError("The synthetic fixture is not approved.")

    try:
        directory = _FIXTURE_DIRECTORY.resolve(strict=True)
        fixture = (directory / f"{case_id}.json").resolve(strict=True)
        if fixture.parent != directory or not fixture.is_file():
            raise SyntheticEmailGateError("The approved fixture location is invalid.")
        context = fixture.read_text(encoding="utf-8")
    except (OSError, RuntimeError, UnicodeError):
        raise SyntheticEmailGateError("The approved fixture could not be read.") from None

    if sha256(context.encode("utf-8")).hexdigest() != approved_digest:
        raise SyntheticEmailGateError("The fixture differs from the approved content.")

    try:
        payload = json.loads(context)
    except (ValueError, RecursionError):
        raise SyntheticEmailGateError("The approved fixture is not valid JSON.") from None
    if not isinstance(payload, dict):
        raise SyntheticEmailGateError("The approved fixture must contain a JSON object.")

    return context
