# Sölufugl

Sölufugl er íslenskt sölutól fyrir Dots, Muse og Grok Bot. Það leitar í staðbundnu safni fyrirtækja og starfsstöðva, les opinbera vefi, skrifar íslensk drög og heldur utan um svör, eftirfylgni og afskráningar. Eigandinn sér um samþykki og sendingar.

## Prófaðu beint í spjalli

Veldu [Dots](solufugl/botar/dots.md), [Meta Muse](solufugl/botar/muse.md) eða [Grok Bot](solufugl/botar/grok.md). Láttu botninn fá skrána eða límdu innihaldið inn í spjall. Það virkar líka án aðgangs að tölvunni þinni. Prófaðu til dæmis þetta erindi.

> Finndu fimm sjálfstæð kaffihús á Akureyri. Staðfestu starfsemina á eigin vef hvers fyrirtækis. Sýndu mér heimildir og hvaða tengiliðaupplýsingar þarf að kanna. Ekki senda neitt.

## Prófaðu leitina

Með Python 3.12 og nýrra má prófa leitina án API-lykla.

```sh
python -m pip install -r requirements.txt
python -m solufugl search "kaffihús á Akureyri" --limit 5
python -m solufugl mcp
```

Vistun fer í `gogn/` í vinnumöppunni. Geymdu gögn og póststillingar utan Git. MCP-þjónninn notar stdio og hefur engin verkfæri til að samþykkja eða senda tölvupóst.

## Gögn

Í opinberri útgáfu eru 10.481 starfsstöð í 69 flokkum. Skráin er úrtak og getur innihaldið úreltar, tvíteknar eða rangt flokkaðar færslur. Hún er ekki opinber fyrirtækjaskrá. Opinber útgáfa sleppir götuheitum, símanúmerum og netföngum. Skoða þarf vef fyrirtækis eða bæta við eigin gögnum.

[Kortagögn](solufugl/data/) eru unnin úr [OpenStreetMap](https://www.openstreetmap.org/copyright) © OpenStreetMap contributors með [Geofabrik](https://download.geofabrik.de/europe/iceland.html) og [Overture Maps Places](https://docs.overturemaps.org/guides/places/). Sameinaður gagnagrunnur fæst undir [ODbL 1.0](licenses/odbl.txt). Frumgögn Overture koma frá Meta, Microsoft, Foursquare, PinMeTo, Uberall, AllThePlaces og OpenTravel undir [CDLA 2.0](licenses/cdla.txt), [Apache 2.0](licenses/apache.txt) og [CC0](licenses/cc0.txt). Breytingar felast m.a. í síun, flokkun, staðsetningu, sameiningu og fækkun reita.

## Uppruni og leyfi

Sjálfstæð íslensk útfærsla með [Sellbird](https://github.com/ethanplusai/sellbird) sem fyrirmynd. Kóði Sölufugls er undir [AGPL-3.0-only](LICENSE). Sjá einnig [tilkynningu Sellbird](licenses/Sellbird.txt) og [leyfi þriðju aðila](licenses/).

