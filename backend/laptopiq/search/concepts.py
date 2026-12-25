"""Everyday phrases for things reviewers have fixed words for.

'Does not make noise in the library' becomes 'quiet', so the word search can find it. The page shows
the word that was searched, so a wrong reading can be seen and removed.
"""

from __future__ import annotations

import re

_CONCEPTS = (  # reviewers' words, everyday phrases
    ("quiet", r"(?:very |really |super )?(?:quiet|silent)(?:ly)?(?: fans?| operation| cooling)?|"
              r"(?:no|not|without|less|low|does ?n[o']?t|never)(?: \w+){0,3} (?:nois[ey]|loud|sound|"
              r"whirring|buzzing)(?: fans?)?|noiseless|fanless|(?:in|for) (?:the |a )?librar(?:y|ies)|"
              r"fan noise|(?:hate |avoid |no )?(?:noisy|loud) fans?"),
    ("keyboard", r"(?:good |great |nice |comfortable |best )?keyboards?|typ(?:e|ing) (?:on |for |a lot|"
                 r"all |comfort)\w*(?: day| hours)?|comfortable (?:to type|typing)(?: on)?|"
                 r"(?:good|nice|comfortable) keys|write (?:a lot|all day|essays|articles|books)|"
                 r"key travel"),
    ("long battery life", r"(?:good |long |great |best |strong |big |huge |all[- ]day |excellent )?"
                          r"battery(?:[- ]life| backup| time)?|(?:wo ?n[o']?t|never|not) die\b(?: \w+){0,5}|(?:lasts?|runs?) (?:\w+ ){0,3}(?:day|"
                          r"long|hours)|(?:without|away from) (?:\w+ ){0,2}(?:charger|charging|plug|"
                          r"socket|outlet)|(?:no|can'?t|cannot|rarely|hardly) (?:\w+ ){0,2}(?:charge|"
                          r"plug|socket|outlet|power point)(?: it)?(?: in)?|load ?shedding|"
                          r"power cuts?"),
    ("bright display", r"(?:bright(?:er)?)(?: (?:display|screen|panel))?|(?:sun(?:light|ny|shine)?|"
                       r"outdoors?|outside|daylight)\b|(?:work|read|use)(?: it)? (?:outdoors?|outside)"),
    ("good speakers", r"(?:good |loud |nice |great )?(?:speakers?|audio|sound(?: quality|s)?)|"
                      r"(?:play|listen(?:ing)? to|hear)(?: to)? (?:\w+ )?(?:music|songs)|music"),
    ("good display", r"(?:good|nice|great|beautiful|excellent|decent|quality) (?:screen|display)"),
    ("sturdy build quality", r"(?:good |solid |sturdy |strong )?build(?: quality)?|sturdy|durable|"
                             r"rugged|robust|tough|(?:not|wo ?n[o']?t|does ?n[o']?t) (?:\w+ )?(?:break|"
                             r"bend)\w*|surviv\w+|drop(?:s|ped)|solid(?:ly)? (?:built|made)"),
    ("accurate colors", r"(?:accurate |true |good |real )?colou?rs?(?:[- ]accura\w+)?|(?:photos?|"
                        r"pictures?) (?:\w+ ){0,3}(?:look|right|true|real)|retouch\w*|srgb"),
    ("cool surface temperatures", r"(?:not|does ?n[o']?t|no|without|never|stays?) (?:\w+ ){0,2}(?:hot|"
                                  r"heat(?:ing)?(?: up)?|overheat\w*|warm|burn\w*|cool)|"
                                  r"(?:on|burn) my (?:lap|legs)|overheat\w*|good cooling|"
                                  r"heating (?:issue|problem)s?"),
    ("upgradeable memory storage", r"upgrad\w+(?: (?:ram|memory|storage))?|(?:add|swap|replace|change|"
                                   r"put in) (?:\w+ ){0,2}(?:ram|memory|storage|drive|ssd|parts?)"
                                   r"(?: later| myself)*|repair\w*|open it (?:up|myself)"),
    ("thin and light", r"thin and light|(?<!yoga )slim(?! ?\d)|(?:easy|light) to carry(?: around)?|carry(?:ing)? "
                       r"(?:it )?(?:around|every ?day|all day|with me)|heavy (?:bag|backpack)|"
                       r"(?:in|for) my (?:back ?pack|bag)"),
    ("touchpad", r"(?:good |great |nice |big )?(?:touch|track|click)[- ]?pads?|without (?:a |the )?"
                 r"mouse|cursor|gestures?|scroll(?:ing)?"),
    ("many ports", r"(?:many |lots of |enough |plenty of |good |all the )?(?:ports|connectors)|dongles?|"
                   r"adapters?|(?:connect|plug in|attach) (?:\w+ ){0,3}(?:monitor|things|devices|"
                   r"projector|printer|usb|screens?)s?|hdmi|ethernet(?: ports?)?|card reader|thunderbolt"),
    ("good webcam", r"(?:good |clear |great |hd )?(?:web ?cam|camera)s?|(?:video|online|zoom) "
                    r"(?:calls?|meetings?|class(?:es)?|teaching|interviews?)|zoom|teach(?:ing)? online|"
                    r"google meet"),
    ("USB-C charging", r"(?:usb|type)[- ]?c charg\w+|charg\w+ (?:\w+ ){0,2}(?:usb|type)[- ]?c|"
                       r"phone'?s? charger|(?:one|same|single) (?:charger|cable)|power ?bank"),
    ("pen support", r"(?:pen|stylus)(?: support| input)?|handwrit\w+|(?:write|draw|sketch)(?:ing)? "
                    r"(?:\w+ ){0,4}(?:screen|hand|notes)|sketch\w*"),
    ("gaming performance", r"(?:smooth(?:ly)?|without) (?:lag|stutter\w*|gaming)|high fps|no lag|"
                           r"(?:newest|latest) (?:titles|shooters)|(?:run|play)s? (?:\w+ ){0,3}"
                           r"smoothly"),
    ("fast SSD", r"fast (?:ssd|storage|drive|boot)|boots?(?: up)? (?:\w+ ){0,2}(?:fast|quick\w*|"
                 r"seconds)|(?:starts?(?: up)?|opens?|copies|loads?) (?:\w+ ){0,4}(?:fast|quick\w*|"
                 r"seconds|no time)"),
    ("matte display", r"mat(?:te|t)?(?: (?:display|screen|panel))?|(?:anti|no|without|non|hate|less)"
                      r"[- ](?:\w+[- ]){0,2}(?:glare|reflect\w*)|glare|reflections?"),
    ("price-performance ratio", r"(?:good |best |great )?value(?: for (?:the )?money)?|bang for "
                                r"(?:the |your |my )?buck|price[- /]?(?:to[- ])?performance(?: ratio)?|"
                                r"for (?:little|less) money|worth the (?:money|price)"),
    ("low power consumption", r"(?:low|little|less|saves?) (?:\w+ )?(?:power|energy|electricity)"
                              r"(?: consumption| use)?|electricity bill|energy[- ]efficien\w+"),
    ("fingerprint reader", r"finger ?prints?(?: (?:reader|sensor|scanner))?|(?:unlock|log ?in|sign in)"
                           r"(?: \w+){0,3} (?:finger|touch\w*|sensor)"),
    ("high contrast", r"(?:high |good |great )?contrast|(?:deep|true|real|dark) (?:blacks?|scenes?)"),
)
_PATTERNS = tuple((words, re.compile(rf"\b(?:{pattern})(?!\w)", re.I)) for words, pattern in _CONCEPTS)


def extract(text: str) -> tuple[str, list[str]]:
    """What is left of the text, and the reviewers' words for what was found."""
    found = []
    for words, pattern in _PATTERNS:
        text, count = pattern.subn(" ; ", text)
        if count:
            found.append(words)
    return text, found
