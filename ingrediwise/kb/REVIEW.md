# KB review checklist

Every entry in `seed_ingredients.json` was drafted by an AI assistant and starts as `verified: false`.
Only `verified: true` entries drive rules (unless `IW_TRUST_UNVERIFIED=1`). For each row: check the
synonyms and tags against the source, fix anything wrong in the JSON, set `verified` to `true`, then
run `python -m ingrediwise.kb.load_kb` to rebuild the database and this file.

Pay special attention to argan, shea, coconut and kukui (classification varies, tagged `contested`),
coconut-derived surfactants, and fuzzy look-alikes (nutmeg, witch hazel, water chestnut).

**0 / 209 verified.**

| ✓ | id | tags | evidence | synonyms | source |
|---|---|---|---|---|---|
| [ ] | `almond` | tree_nut:almond | strong | almond; almonds; almond flour; almond meal; almond butter; almond milk; almond paste; almond extract; marzipan; roasted almonds; sliced almonds; amandes; prunus dulcis | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `sweet_almond_oil` | tree_nut:almond | strong | sweet almond oil; almond oil; prunus amygdalus dulcis oil; prunus amygdalus dulcis (sweet almond) oil; prunus dulcis oil; prunus amygdalus dulcis seed oil; prunus amygdalus dulcis | https://www.fda.gov/cosmetics/cosmetic-ingredients/allergens-cosmetics |
| [ ] | `bitter_almond_oil` | tree_nut:almond | strong | bitter almond oil; prunus amygdalus amara kernel oil; prunus amygdalus amara | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `almond_protein` | tree_nut:almond | strong | hydrolyzed sweet almond protein; hydrolyzed almond protein; almond protein | https://www.fda.gov/cosmetics/cosmetic-ingredients/allergens-cosmetics |
| [ ] | `cashew` | tree_nut:cashew | strong | cashew; cashews; cashew butter; cashew milk; cashew nut; anacardium occidentale; anacardium occidentale seed oil; anacardium occidentale (cashew) seed oil; anacardium occidentale nut oil; cashew oil | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `walnut` | tree_nut:walnut | strong | walnut; walnuts; walnut oil; black walnut; juglans regia; juglans regia seed oil; juglans regia (walnut) seed oil; juglans regia shell powder; juglans nigra | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `hazelnut` | tree_nut:hazelnut | strong | hazelnut; hazelnuts; filbert; filberts; hazelnut oil; hazelnut paste; gianduja; corylus avellana; corylus avellana seed oil; corylus avellana (hazel) seed oil; corylus americana seed oil | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `macadamia` | tree_nut:macadamia | strong | macadamia; macadamia nut; macadamia nuts; macadamia oil; macadamia integrifolia seed oil; macadamia ternifolia seed oil; macadamia tetraphylla seed oil; macadamia integrifolia; macadamiate; phytosteryl macadamiate; macadamia ternifolia | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `pistachio` | tree_nut:pistachio | strong | pistachio; pistachios; pistachio nuts; pistacia vera; pistacia vera seed oil; pistachio oil | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `pecan` | tree_nut:pecan | strong | pecan; pecans; pecan oil; carya illinoinensis; carya illinoinensis seed oil; carya illinoensis seed oil | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `brazil_nut` | tree_nut:brazil_nut | strong | brazil nut; brazil nuts; bertholletia excelsa; bertholletia excelsa seed oil; brazil nut oil | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `pine_nut` | tree_nut:pine_nut | strong | pine nut; pine nuts; pignoli; pinon; pinus koraiensis seed oil | https://www.fda.gov/regulatory-information/search-fda-guidance-documents/guidance-industry-questions-and-answers-regarding-food-allergens-edition-5 |
| [ ] | `tree_nuts_generic` | tree_nut:unspecified | strong | tree nuts; tree nut; treenuts; treenut; nuts; mixed nuts; nut oil; nut butter; nut meal; praline; nougat; nut pieces | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `argan_oil` | tree_nut:argan | contested | argan oil; argania spinosa kernel oil; argania spinosa; argania spinosa (argan) kernel oil | https://www.fda.gov/cosmetics/cosmetic-ingredients/allergens-cosmetics |
| [ ] | `shea_butter` | tree_nut:shea | contested | shea butter; butyrospermum parkii butter; butyrospermum parkii (shea) butter; butyrospermum parkii; vitellaria paradoxa; shea oil | https://www.fda.gov/regulatory-information/search-fda-guidance-documents/guidance-industry-questions-and-answers-regarding-food-allergens-edition-5 |
| [ ] | `coconut` | coconut, tree_nut:coconut | contested | coconut; coconut oil; coconut milk; coconut cream; desiccated coconut; shredded coconut; coconut flour; cocos nucifera oil; cocos nucifera (coconut) oil; cocos nucifera | https://www.fda.gov/regulatory-information/search-fda-guidance-documents/guidance-industry-questions-and-answers-regarding-food-allergens-edition-5 |
| [ ] | `kukui_oil` | tree_nut:kukui | contested | kukui nut oil; kukui oil; aleurites moluccanus seed oil; aleurites moluccana seed oil | https://www.fda.gov/cosmetics/cosmetic-ingredients/allergens-cosmetics |
| [ ] | `peanut` | peanut | strong | peanut; peanuts; peanut butter; peanut flour; peanut oil; groundnut; groundnuts; arachis hypogaea oil; arachis hypogaea; arachis oil | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `sesame` | sesame | strong | sesame; sesame seed; sesame seeds; sesame oil; tahini; benne; sesamum indicum; sesamum indicum seed oil; sesamum indicum (sesame) seed oil | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `milk` | milk:protein, milk:lactose | strong | milk; whole milk; skim milk; nonfat milk; nonfat dry milk; milk powder; dry milk; milk solids; milkfat; milk fat; butter; buttermilk; cheese; yogurt; yoghurt; heavy cream; sour cream; lac; lactis proteinum; milk protein; ghee; unsalted butter; salted butter; sweet cream butter; butter oil; cultured butter | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `whey` | milk:protein, milk:lactose | strong | whey; whey powder; whey protein; whey protein concentrate; whey protein isolate; sweet whey | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `casein` | milk:protein | strong | casein; caseinate; sodium caseinate; calcium caseinate; milk protein concentrate | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `lactose` | milk:lactose | strong | lactose; milk sugar | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `egg` | egg | strong | egg; eggs; egg white; egg whites; egg yolk; egg yolks; whole egg; dried egg; albumen; dried egg whites | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `wheat` | wheat | strong | wheat; wheat flour; enriched wheat flour; whole wheat flour; enriched flour; semolina; durum wheat; wheat gluten; vital wheat gluten; triticum vulgare germ oil; triticum vulgare (wheat) germ oil; wheat germ oil; hydrolyzed wheat protein | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `barley` | gluten | strong | barley; barley malt; malted barley; malt extract; barley malt extract | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `soy` | soy | strong | soy; soya; soybean; soybeans; soy lecithin; soya lecithin; soybean oil; soy protein; soy protein isolate; soy flour; glycine soja oil; glycine soja (soybean) oil; soy sauce; tofu; edamame | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `fish` | fish | strong | fish; anchovy; anchovies; cod; salmon; tuna; fish sauce; fish gelatin | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `shellfish` | shellfish | strong | shrimp; prawn; prawns; crab; lobster; crustacean; crustaceans; shellfish | https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies |
| [ ] | `carmine` | carmine, dye | strong | carmine; cochineal; cochineal extract; ci 75470; e120; carminic acid; natural red 4 | https://www.fda.gov/industry/color-additives/color-additive-status-list |
| [ ] | `red_40` | dye | moderate | red 40; fd&c red no. 40; fd&c red 40; red 40 lake; allura red; allura red ac; e129; ci 16035 | https://www.fda.gov/industry/color-additives/color-additive-status-list |
| [ ] | `yellow_5` | dye | moderate | yellow 5; fd&c yellow no. 5; fd&c yellow 5; yellow 5 lake; tartrazine; e102; ci 19140 | https://www.fda.gov/industry/color-additives/color-additive-status-list |
| [ ] | `yellow_6` | dye | moderate | yellow 6; fd&c yellow no. 6; fd&c yellow 6; yellow 6 lake; sunset yellow; e110; ci 15985 | https://www.fda.gov/industry/color-additives/color-additive-status-list |
| [ ] | `blue_1` | dye | moderate | blue 1; fd&c blue no. 1; fd&c blue 1; blue 1 lake; brilliant blue; e133; ci 42090 | https://www.fda.gov/industry/color-additives/color-additive-status-list |
| [ ] | `red_33` | dye | moderate | red 33; d&c red no. 33; d&c red 33; ci 17200 | https://www.fda.gov/industry/color-additives/color-additive-status-list |
| [ ] | `ppd` | dye, contact_allergen | strong | p-phenylenediamine; paraphenylenediamine; ppd; phenylenediamine | https://www.contactderm.org/ |
| [ ] | `fragrance` | fragrance, fragrance:undisclosed_mix | strong | fragrance; parfum; aroma; perfume; fragrance/parfum; parfum/fragrance; fragrance (parfum); parfum (fragrance); natural fragrance; masking fragrance | https://www.fda.gov/cosmetics/cosmetic-ingredients/allergens-cosmetics |
| [ ] | `essential_oils_generic` | fragrance:essential_oil, fragrance:undisclosed_mix | moderate | essential oil; essential oils; essential oil blend; botanical oil blend | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `lavender_oil` | fragrance:essential_oil | moderate | lavender oil; lavandula angustifolia oil; lavandula angustifolia (lavender) oil; lavender essential oil | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `tea_tree_oil` | fragrance:essential_oil | moderate | tea tree oil; melaleuca alternifolia leaf oil; melaleuca alternifolia (tea tree) leaf oil | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `peppermint_oil` | fragrance:essential_oil | moderate | peppermint oil; mentha piperita oil; mentha piperita (peppermint) oil | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `eucalyptus_oil` | fragrance:essential_oil | moderate | eucalyptus oil; eucalyptus globulus leaf oil | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `rosemary_oil` | fragrance:essential_oil | moderate | rosemary oil; rosmarinus officinalis leaf oil; rosmarinus officinalis (rosemary) leaf oil | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `orange_peel_oil` | fragrance:essential_oil | moderate | orange peel oil; orange oil; citrus aurantium dulcis peel oil; citrus aurantium dulcis (orange) peel oil; citrus sinensis peel oil | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `lemon_peel_oil` | fragrance:essential_oil | moderate | lemon peel oil; lemon oil; citrus limon peel oil; citrus limon (lemon) peel oil | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `bergamot_oil` | fragrance:essential_oil | moderate | bergamot oil; citrus aurantium bergamia peel oil; citrus bergamia peel oil | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `ylang_ylang_oil` | fragrance:essential_oil | moderate | ylang ylang oil; cananga odorata flower oil | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `rose_oil` | fragrance:essential_oil | moderate | rose oil; rose flower oil; rosa damascena flower oil | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `clove_oil` | fragrance:essential_oil | moderate | clove oil; eugenia caryophyllus flower oil; eugenia caryophyllus (clove) flower oil | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `cinnamon_oil` | fragrance:essential_oil | moderate | cinnamon oil; cinnamon bark oil; cinnamomum zeylanicum bark oil; cinnamomum cassia leaf oil | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `geranium_oil` | fragrance:essential_oil | moderate | geranium oil; pelargonium graveolens oil; pelargonium graveolens flower oil | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `chamomile_oil` | fragrance:essential_oil | moderate | chamomile oil; chamomilla recutita flower oil; chamomilla recutita (matricaria) flower oil | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `limonene` | fragrance:allergen | strong | limonene; d-limonene | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `linalool` | fragrance:allergen | strong | linalool | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `citronellol` | fragrance:allergen | strong | citronellol | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `geraniol` | fragrance:allergen | strong | geraniol | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `cinnamal` | fragrance:allergen | strong | cinnamal; cinnamaldehyde; cinnamic aldehyde | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `eugenol` | fragrance:allergen | strong | eugenol | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `isoeugenol` | fragrance:allergen | strong | isoeugenol | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `citral` | fragrance:allergen | strong | citral | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `coumarin` | fragrance:allergen | strong | coumarin | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `farnesol` | fragrance:allergen | strong | farnesol | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `hexyl_cinnamal` | fragrance:allergen | strong | hexyl cinnamal; hexyl cinnamaldehyde | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `amyl_cinnamal` | fragrance:allergen | strong | amyl cinnamal | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `amylcinnamyl_alcohol` | fragrance:allergen | strong | amylcinnamyl alcohol | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `anise_alcohol` | fragrance:allergen | strong | anise alcohol; anisyl alcohol | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `benzyl_benzoate` | fragrance:allergen | strong | benzyl benzoate | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `benzyl_cinnamate` | fragrance:allergen | strong | benzyl cinnamate | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `benzyl_salicylate` | fragrance:allergen | strong | benzyl salicylate | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `cinnamyl_alcohol` | fragrance:allergen | strong | cinnamyl alcohol | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `hydroxycitronellal` | fragrance:allergen | strong | hydroxycitronellal | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `hicc` | fragrance:allergen | strong | hydroxyisohexyl 3-cyclohexene carboxaldehyde; lyral | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `lilial` | fragrance:allergen | strong | butylphenyl methylpropional; lilial | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `methyl_octynoate` | fragrance:allergen | strong | methyl 2-octynoate; methyl heptine carbonate | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `alpha_isomethyl_ionone` | fragrance:allergen | strong | alpha-isomethyl ionone; alpha isomethyl ionone | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `oakmoss` | fragrance:allergen | strong | evernia prunastri extract; oakmoss extract; oak moss extract; evernia prunastri (oakmoss) extract | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `treemoss` | fragrance:allergen | strong | evernia furfuracea extract; treemoss extract; tree moss extract | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `balsam_peru` | fragrance:allergen, contact_allergen | strong | balsam of peru; myroxylon pereirae resin; myroxylon pereirae (balsam peru) resin; peru balsam | https://www.contactderm.org/ |
| [ ] | `benzyl_alcohol` | fragrance:allergen, preservative:benzyl_alcohol | moderate | benzyl alcohol | https://eur-lex.europa.eu/eli/reg/2023/1545/oj |
| [ ] | `methylisothiazolinone` | preservative:methylisothiazolinone, contact_allergen | strong | methylisothiazolinone; mit; 2-methyl-4-isothiazolin-3-one; methylisothiazolinone (mi) | https://www.contactderm.org/ |
| [ ] | `methylchloroisothiazolinone` | preservative:methylchloroisothiazolinone, preservative:methylisothiazolinone, contact_allergen | strong | methylchloroisothiazolinone; mci; kathon cg; methylchloroisothiazolinone/methylisothiazolinone | https://www.contactderm.org/ |
| [ ] | `dmdm_hydantoin` | preservative:formaldehyde_releaser, contact_allergen | strong | dmdm hydantoin | https://www.contactderm.org/ |
| [ ] | `quaternium_15` | preservative:formaldehyde_releaser, contact_allergen | strong | quaternium-15; quaternium 15 | https://www.contactderm.org/ |
| [ ] | `imidazolidinyl_urea` | preservative:formaldehyde_releaser, contact_allergen | strong | imidazolidinyl urea | https://www.contactderm.org/ |
| [ ] | `diazolidinyl_urea` | preservative:formaldehyde_releaser, contact_allergen | strong | diazolidinyl urea | https://www.contactderm.org/ |
| [ ] | `bronopol` | preservative:formaldehyde_releaser, contact_allergen | strong | 2-bromo-2-nitropropane-1,3-diol; bronopol | https://www.contactderm.org/ |
| [ ] | `sodium_hydroxymethylglycinate` | preservative:formaldehyde_releaser, contact_allergen | strong | sodium hydroxymethylglycinate | https://www.contactderm.org/ |
| [ ] | `formaldehyde` | preservative:formaldehyde_releaser, contact_allergen | strong | formaldehyde; formalin; methylene glycol | https://www.contactderm.org/ |
| [ ] | `iodopropynyl_butylcarbamate` | preservative:iodopropynyl_butylcarbamate, contact_allergen | moderate | iodopropynyl butylcarbamate; ipbc | https://www.contactderm.org/ |
| [ ] | `methylparaben` | preservative:paraben | weak | methylparaben | https://eur-lex.europa.eu/eli/reg/2009/1223/oj |
| [ ] | `ethylparaben` | preservative:paraben | weak | ethylparaben | https://eur-lex.europa.eu/eli/reg/2009/1223/oj |
| [ ] | `propylparaben` | preservative:paraben | weak | propylparaben | https://eur-lex.europa.eu/eli/reg/2009/1223/oj |
| [ ] | `butylparaben` | preservative:paraben | weak | butylparaben | https://eur-lex.europa.eu/eli/reg/2009/1223/oj |
| [ ] | `phenoxyethanol` | preservative:phenoxyethanol | weak | phenoxyethanol | https://eur-lex.europa.eu/eli/reg/2009/1223/oj |
| [ ] | `chlorphenesin` | preservative:chlorphenesin | weak | chlorphenesin | https://eur-lex.europa.eu/eli/reg/2009/1223/oj |
| [ ] | `sodium_benzoate` | preservative:benzoate | weak | sodium benzoate; e211 | https://eur-lex.europa.eu/eli/reg/2009/1223/oj |
| [ ] | `potassium_sorbate` | preservative:sorbate | weak | potassium sorbate; e202; sorbic acid | https://eur-lex.europa.eu/eli/reg/2009/1223/oj |
| [ ] | `sls` | irritant | strong | sodium lauryl sulfate; sodium dodecyl sulfate; sls | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `als` | irritant | moderate | ammonium lauryl sulfate | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `sles` | irritant | moderate | sodium laureth sulfate; sles; sodium lauryl ether sulfate | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `alcohol_denat` | irritant | moderate | alcohol denat; alcohol denat.; denatured alcohol; sd alcohol; sd alcohol 40; sd alcohol 40-b; ethanol; alcohol | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `propylene_glycol` | contact_allergen | moderate | propylene glycol | https://www.contactderm.org/ |
| [ ] | `lanolin` | contact_allergen | moderate | lanolin; lanolin alcohol; wool wax; wool wax alcohols; adeps lanae | https://www.contactderm.org/ |
| [ ] | `cocamidopropyl_betaine` | contact_allergen, coconut:derived | moderate | cocamidopropyl betaine; capb | https://www.contactderm.org/ |
| [ ] | `cocamide_dea` | contact_allergen, coconut:derived | moderate | cocamide dea; cocamide diethanolamine | https://www.contactderm.org/ |
| [ ] | `decyl_glucoside` | contact_allergen, coconut:derived | moderate | decyl glucoside | https://www.contactderm.org/ |
| [ ] | `lauryl_glucoside` | contact_allergen, coconut:derived | moderate | lauryl glucoside | https://www.contactderm.org/ |
| [ ] | `coco_glucoside` | contact_allergen, coconut:derived | moderate | coco-glucoside; coco glucoside | https://www.contactderm.org/ |
| [ ] | `sodium_cocoyl_isethionate` | coconut:derived | contested | sodium cocoyl isethionate | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `sodium_cocoamphoacetate` | coconut:derived | contested | sodium cocoamphoacetate | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `retinol` | irritant | moderate | retinol | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `glycolic_acid` | irritant | moderate | glycolic acid | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `menthol` | irritant | moderate | menthol | https://nationaleczema.org/eczema/causes-and-triggers-of-eczema/ |
| [ ] | `propolis` | contact_allergen | strong | propolis; propolis extract; propolis cera | https://www.contactderm.org/ |
| [ ] | `niacinamide` | group:vitamin_b3 | n/a | niacinamide; nicotinamide; vitamin b3 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `ceramide_np` | group:ceramide | n/a | ceramide np; ceramide 3 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `ceramide_ap` | group:ceramide | n/a | ceramide ap; ceramide 6 ii | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `ceramide_eop` | group:ceramide | n/a | ceramide eop; ceramide 1 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `glycerin` | group:humectant | n/a | glycerin; glycerine; glycerol; e422; vegetable glycerin | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `ascorbic_acid` | group:vitamin_c | n/a | ascorbic acid; l-ascorbic acid; vitamin c; e300 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `sodium_ascorbyl_phosphate` | group:vitamin_c | n/a | sodium ascorbyl phosphate | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `magnesium_ascorbyl_phosphate` | group:vitamin_c | n/a | magnesium ascorbyl phosphate | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `ascorbyl_glucoside` | group:vitamin_c | n/a | ascorbyl glucoside | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `tetrahexyldecyl_ascorbate` | group:vitamin_c | n/a | tetrahexyldecyl ascorbate; thd ascorbate | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `ascorbyl_palmitate` | group:vitamin_c | n/a | ascorbyl palmitate; e304 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `ethyl_ascorbic_acid` | group:vitamin_c | n/a | 3-o-ethyl ascorbic acid; ethyl ascorbic acid | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `hyaluronic_acid` | group:humectant | n/a | hyaluronic acid; sodium hyaluronate; hydrolyzed hyaluronic acid | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `panthenol` | — | n/a | panthenol; d-panthenol; dexpanthenol; provitamin b5 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `colloidal_oatmeal` | — | n/a | colloidal oatmeal; avena sativa kernel flour; avena sativa (oat) kernel flour; avena sativa kernel extract | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `squalane` | — | n/a | squalane | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `allantoin` | — | n/a | allantoin | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `water` | — | n/a | water; aqua; aqua/water; water/aqua; eau; purified water; deionized water; filtered water | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `sugar` | — | n/a | sugar; cane sugar; brown sugar; powdered sugar; organic cane sugar; beet sugar | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `salt` | — | n/a | salt; sea salt; sodium chloride; iodized salt | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `corn_syrup` | — | n/a | corn syrup; high fructose corn syrup; glucose syrup; glucose-fructose syrup | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `dextrose` | — | n/a | dextrose; glucose; fructose | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `maltodextrin` | — | n/a | maltodextrin | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `corn_starch` | — | n/a | corn starch; cornstarch; modified corn starch; modified food starch; tapioca starch; potato starch; zea mays starch | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `rice` | — | n/a | rice; rice flour; brown rice; rice milk; brown rice flour; oryza sativa bran oil | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `oats` | — | n/a | oats; rolled oats; whole grain oats; oat flour; oat milk; oat fiber | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `cocoa` | — | n/a | cocoa; cocoa powder; cocoa processed with alkali; cocoa mass; chocolate liquor; unsweetened chocolate; cocoa solids | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `cocoa_butter` | — | n/a | cocoa butter; theobroma cacao seed butter; theobroma cacao (cocoa) seed butter | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `vanilla` | — | n/a | vanilla; vanilla extract; natural vanilla flavor; vanilla bean; vanillin | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `natural_flavors` | hidden_source:possible | n/a | natural flavor; natural flavors; natural flavour; natural flavours; flavoring; flavouring; natural and artificial flavors | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `artificial_flavor` | — | n/a | artificial flavor; artificial flavors; artificial flavour | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `spices` | hidden_source:possible | n/a | spices; spice; spice blend | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `baking_soda` | — | n/a | baking soda; sodium bicarbonate; leavening; baking powder; sodium acid pyrophosphate; monocalcium phosphate; ammonium bicarbonate | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `citric_acid` | — | n/a | citric acid; e330 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `lactic_acid` | — | n/a | lactic acid; e270 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `palm_oil` | — | n/a | palm oil; palm kernel oil; palm fruit oil; elaeis guineensis oil | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `sunflower_oil` | — | n/a | sunflower oil; high oleic sunflower oil; helianthus annuus seed oil; helianthus annuus (sunflower) seed oil; sunflower seed oil | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `canola_oil` | — | n/a | canola oil; rapeseed oil; expeller pressed canola oil | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `olive_oil` | — | n/a | olive oil; extra virgin olive oil; olea europaea fruit oil; olea europaea (olive) fruit oil | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `vegetable_oil` | — | n/a | vegetable oil; vegetable oils; hydrogenated vegetable oil | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `yeast` | — | n/a | yeast; yeast extract; dry yeast | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `vinegar` | — | n/a | vinegar; distilled vinegar; apple cider vinegar | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `pectin` | — | n/a | pectin; fruit pectin; e440 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `gelatin` | — | n/a | gelatin; gelatine | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `guar_gum` | — | n/a | guar gum; e412; locust bean gum; carob bean gum | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `xanthan_gum` | — | n/a | xanthan gum; e415 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `gum_arabic` | — | n/a | gum arabic; acacia gum; gum acacia; e414 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `carrageenan` | — | n/a | carrageenan; e407 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `honey` | — | n/a | honey; mel | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `raisins` | — | n/a | raisins; dried cranberries; dried fruit; dates | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `tocopherol` | — | n/a | tocopherol; tocopherols; mixed tocopherols; vitamin e; tocopheryl acetate; e306 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `sunflower_lecithin` | — | n/a | sunflower lecithin; lecithin; e322 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `mono_diglycerides` | — | n/a | mono and diglycerides; mono- and diglycerides; e471 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `calcium_carbonate` | — | n/a | calcium carbonate; e170 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `sorbitol` | — | n/a | sorbitol; e420 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `nutmeg` | — | n/a | nutmeg; ground nutmeg; myristica fragrans | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `water_chestnut` | — | n/a | water chestnut; water chestnuts | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `fruit_juice` | — | n/a | apple juice concentrate; fruit juice concentrate; lemon juice; lemon juice concentrate; orange juice | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `chicory_root` | — | n/a | chicory root fiber; inulin; chicory root extract | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `niacin_vitamins` | — | n/a | niacin; reduced iron; thiamine mononitrate; riboflavin; folic acid; vitamin d3; vitamin a palmitate; pyridoxine hydrochloride | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `cetearyl_alcohol` | — | n/a | cetearyl alcohol; cetyl alcohol; stearyl alcohol; behenyl alcohol; cetostearyl alcohol | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `stearic_acid` | — | n/a | stearic acid; palmitic acid; myristic acid | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `glyceryl_stearate` | — | n/a | glyceryl stearate; glyceryl stearate se; peg-100 stearate; glyceryl stearate and peg-100 stearate | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `dimethicone` | — | n/a | dimethicone; cyclopentasiloxane; cyclomethicone; dimethiconol; cyclohexasiloxane | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `caprylic_triglyceride` | — | n/a | caprylic/capric triglyceride; caprylic capric triglyceride; medium chain triglycerides | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `isopropyl_myristate` | — | n/a | isopropyl myristate; isopropyl palmitate | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `petrolatum` | — | n/a | petrolatum; petroleum jelly; mineral oil; paraffinum liquidum; paraffin; microcrystalline wax | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `beeswax` | — | n/a | beeswax; cera alba; cera flava | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `carbomer` | — | n/a | carbomer; acrylates/c10-30 alkyl acrylate crosspolymer; acrylates copolymer | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `sodium_hydroxide` | — | n/a | sodium hydroxide; potassium hydroxide; triethanolamine; aminomethyl propanol | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `ethylhexylglycerin` | — | n/a | ethylhexylglycerin | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `caprylyl_glycol` | — | n/a | caprylyl glycol; 1,2-hexanediol; hexylene glycol | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `disodium_edta` | — | n/a | disodium edta; tetrasodium edta; edta; trisodium ethylenediamine disuccinate; tetrasodium glutamate diacetate | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `butylene_glycol` | — | n/a | butylene glycol; propanediol; pentylene glycol; dipropylene glycol | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `aloe` | — | n/a | aloe barbadensis leaf juice; aloe vera; aloe barbadensis leaf extract; aloe barbadensis (aloe vera) leaf juice | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `polysorbate` | — | n/a | polysorbate 20; polysorbate 80; polysorbate 60 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `hydroxyethylcellulose` | — | n/a | hydroxyethylcellulose; cellulose gum; microcrystalline cellulose; hydroxypropyl methylcellulose | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `kaolin` | — | n/a | kaolin; bentonite; talc | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `titanium_dioxide` | — | n/a | titanium dioxide; ci 77891; e171 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `iron_oxides` | — | n/a | iron oxides; ci 77491; ci 77492; ci 77499 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `mica` | — | n/a | mica; ci 77019 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `silica` | — | n/a | silica; hydrated silica; silica dimethyl silylate | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `zinc_oxide` | — | n/a | zinc oxide; ci 77947 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `sodium_citrate` | — | n/a | sodium citrate; trisodium citrate | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `behentrimonium` | — | n/a | behentrimonium chloride; cetrimonium chloride; polyquaternium-10; guar hydroxypropyltrimonium chloride; polyquaternium-7 | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `witch_hazel` | — | n/a | witch hazel; hamamelis virginiana water; hamamelis virginiana (witch hazel) water; hamamelis virginiana leaf extract | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `mango_butter` | — | n/a | mango butter; mangifera indica seed butter; mangifera indica (mango) seed butter | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `jojoba_oil` | — | n/a | jojoba oil; simmondsia chinensis seed oil; simmondsia chinensis (jojoba) seed oil | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `sodium_pca` | — | n/a | sodium pca; urea; betaine | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `retinyl_palmitate` | — | n/a | retinyl palmitate | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `salicylic_acid` | — | n/a | salicylic acid; beta hydroxy acid | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `cholesterol` | — | n/a | cholesterol; phytosphingosine; sodium lauroyl lactylate | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `dimethyl_isosorbide` | — | n/a | dimethyl isosorbide; isododecane; isohexadecane | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `glyceryl_glucoside` | — | n/a | sodium lactate; glyceryl glucoside; trehalose; sodium gluconate | https://ec.europa.eu/growth/tools-databases/cosing/ |
| [ ] | `emulsifiers_misc` | — | n/a | cetearyl glucoside; sorbitan olivate; cetearyl olivate; ceteareth-20; steareth-21; steareth-2; polyglyceryl-3 diisostearate; sodium stearoyl glutamate | https://ec.europa.eu/growth/tools-databases/cosing/ |
