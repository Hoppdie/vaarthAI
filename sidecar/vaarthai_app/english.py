"""Everyday English words that must never become a glossary rule.

Correcting "him" to "her" fixes one sentence. Learned as a rule it would rewrite
every "him" from then on, so is_everyday() decides what Teach may learn.
"""

import re

_WORDS = set("""
a able about above accept across act add afraid after again against age ago agree ahead air all
allow almost alone along already also always am among an and angry animal another answer any anybody
anyone anything anyway apart app appear apple are area arm around arrive art as ask at ate aunt away
baby back bad bag ball bank bath be bear beat beautiful became because become bed been before began
begin behind being believe below beside best better between beyond big bike bill bird birthday bit
black blood blue board boat body book born boss both bottle bottom bought bowl box boy bread break
breakfast bring broke broken brother brought brown build building bus business busy but buy by cake
call called came can cannot car card care careful carry case cash cat catch caught cause centre
chair chance change cheap check child children choose church city class clean clear clever clock
close clothes cloud coat code coffee cold collect college colour color come company complete computer
cook cool copy corner correct cost could count country couple course cousin cover crazy cross cry cup
cut dad dance danger dark date daughter day dead deal dear death decide deep delete did die
difference different difficult dinner direction dirty do doctor does dog doing done door down dream
dress drink drive drop dry during each ear early earth east easy eat edge egg eight either else email
empty end enemy english enjoy enough enter even evening ever every everybody everyone everything
exam example except excuse expect expensive explain eye face fact fail fall false family famous far
farm fast fat father favourite fear feel feet fell felt few field fight file fill film final find
fine finger finish fire first fish fit five fix floor flower fly follow food foot football for
forget forgot form forward found four free fresh friday friend friends from front fruit full fun
funny future game garden gate gave get gift girl give glad glass go god goes going gold gone good
got grandfather grandmother great green grey ground group grow guess guy had hair half hall hand
happen happy hard has hat hate have he head health hear heard heart heat heavy held hello help her
here hers herself hey hi high hill him himself his hit hold holiday home hope horse hospital hot
hotel hour house how however huge human hundred hungry hurry hurt husband i ice idea if ill
important in inside instead interesting into is island it its itself job join joke july jump june
just keep kept key kid kill kind king kitchen knee knew knife know lady lake lame land language
laptop large last late later laugh lazy lead learn least leave left leg less lesson let letter life
lift light like line lion list listen little live long look lose lost lot loud love low luck lucky
lunch machine mad made mail main make man many map mark market married matter may maybe me meal mean
meat medicine meet meeting member men message met middle might mile milk million mind mine minute
miss mistake mobile mom moment monday money month moon more morning most mother mountain mouth move
movie mr mrs much mum music must my myself name near nearly neck need neighbour neither never new
news next nice night nine no nobody noise none nor north nose not note nothing notice now number of
off offer office often oh oil ok okay old on once one only open or orange order other our ours
ourselves out outside over own page paid pain paint pair paper parent parents park part party pass
past pay peace pen people pepper perfect perhaps person phone photo picture piece pig place plan
plane plant play please point police poor possible post present pretty price problem project promise
proud pull push put queen question quick quickly quiet quite rain ran read ready real really reason
receive red remember repeat reply report rest restaurant return rice rich ride right ring rise river
road rock room round rule run sad safe said salt same sand sat saturday save saw say says school sea
seat second see seem seen sell send sent serious seven several shall she ship shirt shoe shop short
should shoulder shout show shut sick side sign silly simple since sing single sir sister sit six
size sky sleep slow slowly small smell smile snow so soft some somebody someone something sometimes
son song soon sorry sort sound south speak special speed spell spend spoke spoon sport spring stand
star start station stay steal step still stone stop store story straight strange street strong
student study stupid such sudden suddenly sugar summer sun sunday super sure surprise sweet swim
table take talk tall taste tea teach teacher team tell ten test than thank thanks that the their
theirs them themselves then there these they thick thin thing things think third this those though
thought thousand three through throw thursday ticket tie till time tired to today together told
tomorrow tonight too took top touch towards town train travel tree trip trouble true try tuesday
turn twelve twenty twice two type ugly uncle under understand until up upon us use used useful usual
usually very video village visit voice wait wake walk wall want war warm was wash watch water way we
wear weather website wednesday week weekend weight welcome well went were west wet what whatever when
where whether which while white who whole whom whose why wide wife will win wind window wine winter
wish with without woman women won wonderful word work world worry worse worst would write wrong wrote
yard year years yellow yes yesterday yet you young your yours yourself zero
cant couldnt didnt doesnt dont hadnt hasnt havent im isnt ive shes hes thats theres theyre wasnt
wont wouldnt youre
""".split())

_SUFFIXES = ("s", "es", "ed", "d", "ing", "er", "ers", "est", "ly", "'s")


def _known(word: str) -> bool:
    word = word.replace("’", "'")
    if word.replace("'", "") in _WORDS or word.isdigit():
        return True
    return any(word.endswith(s) and (word[: -len(s)] in _WORDS or word[: -len(s)] + "e" in _WORDS)
               for s in _SUFFIXES)


def is_everyday(phrase: str) -> bool:
    """True if every word is ordinary English (or a number), so a rule would do harm."""
    words = re.findall(r"[\w'’\u0B80-\u0BFF]+", phrase.lower())
    return all(map(_known, words))
