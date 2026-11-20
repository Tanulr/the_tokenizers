# IngrediWise: Your Personalized AI Companion for Food, Skincare, Makeup, and Everyday Products

**Team name:** the_tokenizers

## 1. Problem

Consumers with food allergies, skin conditions, autoimmune conditions, ingredient sensitivities, or specific dietary and lifestyle goals struggle to determine whether the products they buy are suitable for their individual needs. This applies to the food they eat and to everything that touches their skin: skincare, makeup, and everyday products such as soaps, shampoos, deodorants, and laundry detergents. While shopping at retailers such as Walmart, Target, and beauty stores, they must manually examine ingredient lists, decipher unfamiliar chemical names, research potential allergens or irritants, and compare products against their personal health conditions and preferences.

In food, this means spotting hidden allergens, additives, and nutritional content that conflicts with a diet or health condition. For products that touch the skin, it means decoding long ingredient lists written in technical INCI names (for example, "parfum" for fragrance or "tocopherol" for vitamin E) to find fragrances, preservatives, dyes, pore-clogging oils, or active ingredients that may cause allergic reactions, irritation, or breakouts. A person with sensitive skin may carefully choose a fragrance-free moisturizer, only to have a reaction caused by their foundation, shampoo, or laundry detergent. Existing product labels and generic safety ratings rarely explain how a particular product relates to an individual's unique health profile, making informed purchasing decisions time-consuming and uncertain.

## 2. User

Our primary user, and the person we will design the MVP around first, is a **shopper with a tree-nut allergy and eczema**. We chose to start with this user because the stakes are high: a missed nut ingredient can cause a serious allergic reaction, and a fragranced product can trigger an eczema flare. This user also needs every product category IngrediWise covers, which directly tests our cross-category approach. They must check a granola bar for almonds, but they also need to know that a body lotion contains sweet almond oil. Because fragrance can irritate their skin, they need to check their moisturizer, lipstick, deodorant, and detergent, not just one of them. Today they do this by reading every label themselves, one product at a time.

After the MVP, we plan to expand to other health-conscious shoppers, such as people managing other food allergies, acne-prone or sensitive skin, rosacea, contact dermatitis, autoimmune conditions, or dietary goals such as keto or weight loss.

Unlike existing applications that primarily provide generic ingredient ratings, nutritional scores, or analysis limited to a single product category, IngrediWise aims to **evaluate food, skincare, makeup, and everyday skin-contact products using one personalized health and lifestyle profile**. A sensitivity entered once is checked everywhere it could appear. Users would choose it to reduce the effort of researching products individually and to receive explanations relevant to their own needs. We envision a freemium model with basic product scanning available for free and advanced personalized analysis through a subscription. We still need to validate user trust, willingness to pay, and whether shoppers find cross-category personalization more valuable than existing specialized applications.

## 3. MVP

The MVP will be a mobile-friendly web application that serves as an AI-powered shopping companion for four product categories:

- **Food:** packaged food and beverages.
- **Skincare:** facial and body skincare, including cleansers, moisturizers, serums, sunscreens, and body lotions.
- **Makeup:** foundation, concealer, powder, lipstick and lip products, eye makeup, and makeup removers.
- **Everyday skin-contact products:** soaps and body washes, shampoos and conditioners, deodorants, hand sanitizers, laundry detergents, fabric softeners, and dishwashing liquids.

Users begin by creating a personalized profile containing their allergies, known ingredient sensitivities, relevant health conditions, dietary restrictions, skin type and skin concerns (such as dry, oily, sensitive, acne-prone, eczema, or rosacea), and lifestyle goals such as weight loss, keto, or high-protein nutrition. For our primary user, this profile would include a tree-nut allergy, eczema, and fragrance sensitivity. While shopping, users scan a product barcode or photograph its ingredient label, after which the application retrieves or extracts product information and analyzes its ingredients against the user's profile.

The application then generates a **personalized product assessment**:

- **For food products,** it highlights potential allergens, ingredients that conflict with dietary restrictions, user-specified health-related concerns, nutritional benefits, and compatibility with personal goals.
- **For skincare and makeup,** it highlights potential allergens, fragrance components, preservatives, dyes and other commonly reported irritants, ingredients that may be pore-clogging for acne-prone users, and compatibility with the user's skin type and concerns. Products used near the eyes or on the lips are noted where relevant.
- **For everyday skin-contact products,** it highlights fragrances, preservatives, dyes, and other commonly reported irritants, taking into account whether the product is rinsed off (such as shampoo), left on the skin (such as deodorant), or touches the skin indirectly (such as detergent residue on clothing).

For example, our primary user might scan four products in one shopping trip. A granola bar is flagged for almonds. A fragranced moisturizer and a laundry detergent each receive a fragrance-related caution because of the user's eczema, while a shopper without that sensitivity would see no such personalized flag. A body lotion is flagged for sweet almond oil (listed on the label as *Prunus Amygdalus Dulcis* oil) because of the same user's food allergy. The application will translate technical ingredient names into plain language, explain which ingredients influenced its assessment, distinguish confirmed matches from uncertain concerns, and provide a simple summary to support purchasing decisions.

**Not in the MVP:** Products that rarely touch the skin, such as surface and bathroom cleaners, air fresheners, and pesticides (possible future expansion); medical or dermatological diagnosis; predictions of skin reactions or autoimmune flare-ups; automated purchasing; retailer checkout integrations; and personalized product recommendations requiring extensive medical records. The MVP will focus on identifying documented ingredients and matching them against user-provided sensitivities and established ingredient information, rather than making unsupported medical claims.

## 4. Data

We will use publicly available product databases, primarily **Open Food Facts** for food and beverages and **Open Beauty Facts** for skincare, makeup, and personal care products, supplemented by ingredient labels and manufacturer product information. For laundry detergents and other household products, which have limited open database coverage, we will rely on manufacturer ingredient disclosures and label photos. We will build curated ingredient references for each category:

- **Food:** major food allergens (including tree nuts and their alternate names), common additives, and their alternate names.
- **Skincare, makeup, and personal care:** INCI ingredient names mapped to common names and synonyms, nut-derived ingredients (such as sweet almond, macadamia, walnut, and argan oils and extracts), recognized fragrance allergens, preservatives and dyes known to cause reactions, and commonly reported irritants and pore-clogging ingredients, each tagged with how well supported the concern is.
- **Laundry and household products:** common fragrances, preservatives, enzymes, optical brighteners, and surfactants reported to cause skin irritation.

Synthetic user profiles will center on our primary user, with variations (tree-nut allergy only, eczema only, both, and neither) to confirm that the same product is flagged differently for different people. Additional profiles will represent other allergies, sensitivities, skin types and concerns, health conditions, and lifestyle goals during testing.

## 5. Models and APIs

- **LLM:** Lightweight language model for ingredient interpretation and personalized explanations.
- **Vision/OCR:** Extract ingredient lists and product information from photographs, including small-print and curved packaging on skincare, makeup, and personal care products.
- **Retrieval:** Public product databases and curated ingredient references for each category, including INCI synonym mapping.
- **Estimated cost:** Approximately $0.001 to $0.02 per product assessment, to be validated during development.

## 6. Evaluation

We will test the application using a balanced set of food, skincare, makeup, and everyday skin-contact products and synthetic user profiles, comparing generated assessments against verified ingredient labels and manually established matching rules. The test set will include cross-category cases, such as nut-derived oils in skincare and personal care products. Each measure will be reported separately for each category so weaknesses in one category are not hidden by the others.

| Measure | Target |
| --- | --- |
| Known allergen/sensitivity match recall | ≥ 99% |
| Ingredient extraction accuracy | ≥ 95% |
| Ingredient name normalization (INCI and synonym mapping) | ≥ 95% |
| Personalized rule-matching accuracy | ≥ 90% |
| Product assessment response time | Under 5 seconds |

## 7. Risks

| Risk | Fallback |
| --- | --- |
| Incomplete product databases or ingredient labels (coverage is likely thinner for skincare and makeup than food, and thinnest for laundry and household products) | Allow users to photograph and manually verify product labels |
| Incomplete ingredient disclosure on some products (for example, fragrance listed as a single ingredient, or partial lists on detergents) | Flag undisclosed or grouped ingredients as an uncertain concern for users with related sensitivities |
| Technical or inconsistent ingredient names on skincare, makeup, and personal care labels | Maintain a curated INCI and synonym dictionary; flag unrecognized ingredients as uncertain rather than ignoring them |
| Missed tree-nut ingredient for a user with a serious allergy | Never describe a product as "safe"; report "no listed tree-nut ingredients found," and treat "may contain" warnings and unclear ingredients as uncertain concerns |
| Unsupported medical claims or incorrect health assessments | Restrict assessments to evidence-supported concerns and user-defined sensitivities |
| Skin reactions vary widely between individuals | Avoid "safe for your skin" claims; present flags as potential concerns and encourage patch testing for new skincare and makeup products |
| AI hallucinations or incorrect ingredient interpretation | Use deterministic matching and curated ingredient references |
| Sensitive user health information and privacy | Minimize stored information and provide profile deletion controls |
