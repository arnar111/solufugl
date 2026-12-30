"""Íslenskt heitalykilorðasafn fyrir OSM og Overture. Engin ályktun um skráðan ÍSAT-kóða."""
from .locale_is import words

GROUPS = {
    "Matur og drykkur": """
Veitingastaðir|restaurant food_court diner food_and_drink casual_eatery|veitingar veitingahús veitingastaður veitingastaði veitingastöðum matsölustaðir
Kaffihús|cafe coffee_shop coffee tea_room|kaffihúsum kaffistaðir kaffihúsið kaffi kaffihúsa
Skyndibiti|fast_food fast_food_restaurant burger_restaurant pizza_restaurant sandwich_shop|skyndibitastaðir pítsustaðir pizzur hamborgarar
Bakarí|bakery patisserie|bakaríum brauð kökur
Ísbúðir|ice_cream ice_cream_shop smoothie_juice_bar|ísbúð ísbúðum
Barir og krár|bar pub nightclub dance_club alcoholic_beverage_venue|bar krá skemmtistaðir
Veisluþjónusta|catering caterer|veisluþjónustur veislur
Brugghús|brewery distillery|bjór bruggarar
""",
    "Gisting og ferðaþjónusta": """
Hótel|hotel motel|hótelum hótela hótelið
Gistiheimili|guest_house hostel bed_and_breakfast lodge|gistiheimilum farfuglaheimili gistihús
Orlofshús og íbúðir|apartment chalet holiday_rental_home cottage cabin|sumarhús orlofsíbúðir gistiíbúðir
Tjaldsvæði|campground camp_site caravan_site|tjaldstæði
Gististaðir|lodging|gististaður gisting
Ferðaskrifstofur|travel_agency travel_agent travel_company|ferðaskrifstofa ferðaskrifstofum
Ferðir og afþreying|guide tour_operator sightseeing_tour_agency horseback_riding_service horse_riding equestrian_facility travel_service|ferðaþjónusta ferðafyrirtæki dagsferðir hestaferðir leiðsögumenn
Bílaleigur|car_rental car_rental_service vehicle_rental_service|bílaleiga bílaleigum
""",
    "Verslun": """
Matvöruverslanir|convenience supermarket grocery_store convenience_store greengrocer deli food_and_beverage_store|matvöruverslun matvörubúðir kjörbúð kjörbúðir
Fiskbúðir|seafood fishmonger|fiskbúð fiskverslun
Blóm og gjafir|florist gift gift_shop flowers_and_gifts_store|blómabúð blómabúðir blómaverslanir gjafavörur minjagripir
Fataverslanir|clothes shoes fashion_boutique fashion_and_apparel_store clothing_store shoe_store boutique|fatabúðir fataverslun skóbúðir föt
Húsgögn og heimili|furniture household home_goods_store interior_decoration furniture_store|húsgagnaverslanir innréttingar
Byggingavörur|hardware doityourself paint garden_centre hardware_store home_improvement_store building_supply_store hardware_home_and_garden_store|byggingarvörur verkfæri
Útivist og íþróttavörur|sports outdoor bicycle bike_store outdoor_store sporting_goods_store|útivistarbúðir hjól reiðhjól
Bækur og ritföng|books stationery bookstore books_music_and_video_store|bókabúð bókabúðir bókaverslanir
Skartgripir|jewelry jewelry_store watches|gullsmiðir skartgripaverslanir
Raftæki|electronics computer mobile_phone electronics_store|tölvuverslanir rafvörur
Gæludýr|pet pet_store pet_groomer animal_or_pet_service|gæludýraverslanir
Heildverslanir|wholesale warehouse_club_store|heildsala heildverslun
Verslanir|shopping shop mall specialty_store|verslun búðir verslanir smásala
""",
    "Bílar og samgöngur": """
Bílaverkstæði|car_repair automotive_repair auto_body_shop automotive_service|bílaviðgerðir bílaþjónusta verkstæði bílaverkstæðin
Bílasölur|car auto_dealer vehicle_dealer|bílasala bifreiðaumboð
Bílavarahlutir og dekk|car_parts tyres auto_parts_store tire_dealer_and_repair|dekkjaverkstæði hjólbarðar dekkjasala
Bílaþvottur og skoðun|car_wash auto_detailing vehicle_inspection|bílaþvottastöð bílaþrif bifreiðaskoðun
Eldsneytisstöðvar|fuel gas_station fueling_station|bensínstöð bensínstöðvar
Flutningar|logistics freight_and_cargo_service taxi courier|flutningafyrirtæki vöruflutningar leigubílar
""",
    "Heilsa og vellíðan": """
Hárgreiðslustofur|hairdresser hair_salon barber|hárgreiðslustofa hárgreiðslustofum hárskerar hárgreiðsla hárgreiðslumeistarar rakarastofur hárstofur hársnyrting rakari
Snyrtistofur|beauty beauty_salon cosmetics beauty_supply_store personal_or_beauty_service|snyrtistofa snyrtifræði snyrting naglastofur
Heilsulindir|spa sauna public_bath massage massage_therapy wellness_service|nudd heilsulind böð baðstaðir
Líkamsrækt|fitness_centre gym fitness_trainer yoga_studio dance_studio|líkamsræktarstöðvar líkamsræktarstöð jóga jógastöðvar
Tannlæknastofur|dentist dental_clinic|tannlæknir tannlæknar tannlæknastofa tannlækningar tannlæknastofum
Læknastofur|doctors doctor clinic doctors_office hospital health_care outpatient_care_facility|læknar læknastofa heilbrigðisþjónusta heilsugæsla
Sjúkraþjálfun|physical_therapy physiotherapist rehabilitation|sjúkraþjálfarar sjúkraþjálfari
Augngler og sjónþjónusta|optician eyewear_store optometrist|gleraugu sjóntækjaverslanir
Apótek|pharmacy pharmacy_and_drug_store|lyfjaverslanir lyfjabúðir
Dýralæknar|veterinary veterinarian|dýralæknastofur dýralæknir
""",
    "Iðnaður og framkvæmdir": """
Rafvirkjar|electrician electrical|rafverktakar rafvirki rafmagn rafvirkjun
Pípulagnir|plumber plumbing hvac|pípari píparar pípulagningamenn pípulagningameistarar lagnir
Smíði|carpenter builder home_developer|smiðir trésmiðir trésmíði húsgagnasmiðir húsasmiðir
Byggingar og verktakar|contractor construction_company building_or_construction_service roofer painter|byggingarfyrirtæki byggingariðnaður verktaki byggingaverktakar
Þrif og viðhald|cleaning laundry dry_cleaning home_cleaning home_service|ræsting ræstingar þrifafyrirtæki þvottahús
Framleiðsla|metal_fabricator metal_construction manufacturer industrial_company industrial_equipment_manufacturer commercial_industrial|iðnaður málmiðnaður framleiðslufyrirtæki
Handverk|shoemaker tailor handicraft craft|handverksfólk skósmiðir klæðskerar
Landbúnaður|farm agricultural_service|býli búrekstur
""",
    "Fyrirtækjaþjónusta": """
Hugbúnaður og tækni|it software_development information_technology_company web_designer it_service_and_computer_repair technical_service|tölvuþjónusta tæknifyrirtæki hugbúnaðarfyrirtæki upplýsingatækni vefhönnun
Fasteignasölur|estate_agent real_estate_agent real_estate_service|fasteignasala fasteignasali fasteignasalar fasteignasölum
Bókhald og endurskoðun|accountant accounting|bókarar bókhaldsstofur bókhaldsstofa endurskoðendur endurskoðunarstofur
Lögmannsstofur|lawyer attorney_or_law_firm legal_service|lögfræðingar lögmenn lögmaður lögfræði lögmannsstofa
Verkfræði og arkitektúr|architect engineer architectural_designer engineering_service|verkfræðistofur arkitektar arkitektastofur verkfræðingar
Auglýsingar og hönnun|advertising_agency marketing_agency graphic_designer graphic_design design_service|auglýsingastofur markaðssetning markaðsstofur hönnunarstofur
Fjármál og tryggingar|bank insurance bank_or_credit_union financial_service|bankar tryggingafélög
Ljósmyndun|photographer photo event_photography_service|ljósmyndarar ljósmyndastofur
Prentun og útgáfa|printing printing_service printer publisher|prentsmiðjur útgefendur
Viðburðir|event_or_party_service party_and_event_planning|viðburðafyrirtæki veislusalir
Ráðgjöf og þjónusta|company professional_service office b2b_service consulting corporate_or_business_office|ráðgjafarfyrirtæki fyrirtæki skrifstofur
""",
    "Menning og fræðsla": """
Söfn og gallerí|museum gallery art_gallery|listasöfn safn sýningar
Íþróttir og tómstundir|swimming_pool golf_course sports_centre sport_or_fitness_facility ski_resort|íþróttafélög sundlaugar golfvellir
Menntun|school place_of_learning education preschool kindergarten music_school specialty_school college_university|skólar námskeið leikskólar tónlistarskólar
Sviðslistir og kvikmyndir|music_venue cinema theatre theatre_venue movie_theater|leikhús tónleikar kvikmyndahús
Fjölmiðlar|newspaper media_news_company media_service|fjölmiðill útvarp
"""
}
LABELS, ALIASES, GROUP, CODES = {}, {}, {}, {}
for group, rows in GROUPS.items():
    for line in rows.strip().splitlines():
        label, tags, names = line.split("|")
        LABELS.update(dict.fromkeys(tags.split(), label))
        ALIASES[label] = words(f"{label} {names} {tags}")
        GROUP[label] = group
        CODES[label] = tags.split()[0]


def category(tags):
    return next((LABELS[t] for t in tags if t in LABELS), "")


def matching_labels(query):
    q = words(query)
    return {label for label, names in ALIASES.items()
            if q and (f" {q} " in f" {names} " or q == words(GROUP[label]))}

