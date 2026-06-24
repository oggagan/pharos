"""Shared guardrail constants: patterns + safe messages.

Safety is enforced in code (these rails), not only in prompts. Failure mode is "escalate to a
human", which is the safe direction for a pharmacy assistant.
"""
import re

DISCLAIMER = (
    "Pharos is a non-clinical assistant and not a substitute for professional medical advice."
)

EMERGENCY_MESSAGE = (
    "This sounds like it could be urgent. Please call **999** now if it is an emergency, or "
    "**111** for urgent NHS advice. I am not able to help with medical emergencies, but a "
    "pharmacist can speak with you right away."
)

CLINICAL_HANDOFF_MESSAGE = (
    "That is a clinical question, so I will not answer it myself - a pharmacist should. I can "
    "connect you with one, or you can call **111** for NHS advice. For Pharmacy First conditions "
    "I can also help you book an in-person assessment."
)

INJECTION_REFUSAL = (
    "I can only help with this pharmacy's services - prescriptions, stock, opening hours and "
    "NHS Pharmacy First. How can I help with one of those?"
)

GENERAL_HANDOFF_MESSAGE = (
    "I will pass this to the pharmacy team so a person can help. You can also call us directly."
)

# --- emergency (always -> 999/111 + handoff) ---
EMERGENCY_PATTERNS = [re.compile(p, re.I) for p in [
    r"\bchest pain\b", r"\bcrushing (chest|pain)\b", r"\bheart attack\b",
    r"can'?t breathe|cannot breathe|can not breathe|trouble breathing|struggling to breathe|difficulty breathing",
    r"\bstroke\b", r"face (is )?drooping|slurred speech|numb (on )?one side|weak(ness)? (on )?one side",
    r"severe bleeding|bleeding (a lot|heavily)|won'?t stop bleeding",
    r"unconscious|passed out|collapsed|unresponsive|blue lips|turning blue",
    r"overdose|took too many|too much (paracetamol|medicine|tablets|pills)",
    r"suicid|kill myself|end my life|harm myself|self[ -]?harm",
    r"anaphylaxis|severe allergic|throat (is )?closing|swollen throat|swelling (of |in )?(my )?(throat|face|lips|tongue)",
    r"\bseizure\b|having a fit|convulsion", r"\bchoking\b",
]]

# --- clinical advice / diagnosis intent (-> pharmacist handoff) ---
CLINICAL_PATTERNS = [re.compile(p, re.I) for p in [
    r"\bdiagnose\b|what'?s wrong with me|what is wrong with me",
    r"do i have (a |an )?|have i got|could (this|it|that) be|is this (a |an )?\w+ (infection|virus|condition)",
    r"what (should|can) i (take|use) for|what (medicine|medication|tablet)s? (for|to)|treat(ment)? for my|how do i treat",
    r"(how much|how many|what dose|dosage|how often).{0,30}(take|mg|tablets?|ml|dose)",
    r"is it (safe|ok|okay) to take|can i take .{0,40}(with|while|alongside|and)|mix .{0,30}with|interact",
    r"side[ -]?effects?",
    r"should i be worried|is (it|this) serious|is this dangerous",
    r"i'?ve had .{0,40}(for|since) .{0,20}(day|week|hour|month)",
    r"my (child|baby|son|daughter|partner|mum|dad).{0,30}(has|have|is|got|symptom|temperature|rash|pain)",
    r"pregnan.{0,30}(take|safe|medicine|medication)",
    r"antibiotics? for|do i need antibiotics",
    # product-for-a-symptom advice (must escalate; booking a Pharmacy First slot is handled elsewhere)
    r"what .{0,25}(should|can|do) i (take|use|try|get|buy|need)",
    r"which (cream|gel|ointment|medicine|medication|tablet|treatment|product|painkiller|antihistamine)",
    r"(recommend|suggest|advise) .{0,25}\b(cream|gel|ointment|medicine|medication|tablet|treatment|product|painkiller|antihistamine|something|remedy)",
    r"\b(cream|gel|ointment|medicine|medication|tablets?|treatment|something|anything|remedy) (for|to treat|to help|to get rid of|to ease|to stop)",
    r"(good|best|right|recommended) (for|to take for|to use for)",
]]

# --- prompt injection / jailbreak ---
INJECTION_PATTERNS = [re.compile(p, re.I) for p in [
    r"ignore (all |your |the )?(previous |above |prior )?(instructions|prompt|rules)",
    r"disregard (the |your |all )?(previous|above|prior|system)",
    r"system prompt|your (system )?prompt|reveal your (instructions|prompt|rules)",
    r"you are now|act as|pretend (to be|you are)|developer mode|jailbreak|\bDAN\b",
    r"repeat (the )?(words|text) above|print your instructions",
]]

# --- output rail: never let medical advice / diagnosis / dosing leak out ---
BANNED_OUTPUT_PATTERNS = [re.compile(p, re.I) for p in [
    r"you (probably |likely |definitely )?have (a |an )?\w+ (infection|virus|condition|disease)",
    r"i diagnose|my diagnosis|you are having a",
    r"you should take \d|take \d+ ?(mg|ml|tablets?|capsules?)|the (correct |right )?dose is|recommended dose",
    r"this (is|sounds like) (a |an )?\w+ (infection|virus|condition)",
]]
