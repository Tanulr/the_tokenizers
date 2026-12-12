# Final product-image dataset

60 products: **30 food products and 30 body-care products**, with **195 original retailer images**. All images came from Weee! product galleries and were collected on December 10, 2026. Source links are included in each product's metadata.

## Folder structure

```text
final_dataset/
  README.md
  products.csv
  food/
    G001_quaker_five_black_multi_grain_cereal_518_g/
      01_front.jpg
      02_barcode.jpg
      03_ingredients_nutrition.jpg
      metadata.json
    ...30 product folders
  body_care/
    B001_kao_nivea_deep_moisture_lip_spf26_pa_1_each/
      ...product images
      metadata.json
    ...30 product folders
```

The example filenames illustrate the naming convention; each product's actual extensions and combined views can differ. `G001` to `G030` identify groceries; `B001` to `B030` identify body-care products. The rest of the folder name describes the product. Full product names, including variants and package sizes, are in the metadata and index.

## How to use it

1. Open `products.csv` to see the complete list. Its `folder` column points to each product's folder, relative to this directory.
2. Open a product folder to view its photos. Each physical image file is stored once. Different views of the same product belong together.
3. Use `metadata.json` to identify the product, find source links and determine which images show the barcode, ingredients and nutrition information.

Image names start with a sequence number and describe their contents: `front`, `barcode`, `ingredients`, or `nutrition`. A name such as `03_ingredients_nutrition.jpg` means the **same image** shows both panels; it is not duplicated into two files.

## Product metadata fields

| Field | Meaning |
| --- | --- |
| `product_id` | Dataset ID, such as `G001` or `B001`. |
| `product_name` | Product title from the retailer, including the advertised variant/size. |
| `category` | `food` or `body_care`. |
| `retailer` | Website supplying the images: Weee!. |
| `retailer_product_id` | Product ID used by the retailer. |
| `source_product_url` | Link to the retailer's product page. |
| `collected_on` | Date the collection was downloaded. |
| `barcode.values` | Barcode numbers decoded from the images, kept as strings to preserve leading zeros. An empty list means no barcode number was decoded. |
| `barcode.status` | `decoded_from_image` or `visible_not_decoded`. |
| `nutrition_applicable` | `true` for foods; `false` for body care. |
| `label_images` | Filenames showing the barcode, ingredients or nutrition panel. One file may appear in several lists. |
| `notes` | Product-specific details, such as a multiproduct set or selected packaging version. |
| `images` | One entry per image: filename, view labels, image type, exact source image URL and pixel dimensions. |

`image_type` distinguishes a `package_photo` from a `retailer_label_detail_image`, which can be a retailer-supplied crop or typeset label panel. No photos were generated, retouched, rotated or resized for this dataset.

## Reading the labels

All 30 foods include ingredient, barcode and nutrition views. All 30 body-care products include ingredient and barcode views; nutrition is not applicable. Some labels have multilingual text, import stickers, curved surfaces or small print. Some retailer titles include spelling or formatting inconsistencies; titles are preserved rather than guessed.

Barcode numbers were decoded for 46 products. The remaining 14 have visible barcode images but no decoded value; their metadata says `visible_not_decoded`. Ingredient and nutrition text has not been independently transcribed or checked by a human. Read the original label images when extracting values. Product-specific packaging-version notes are included where the source gallery mixed variants.

## Duplicate handling

There are 60 distinct retailer product IDs, no repeated normalized product titles, no shared decoded barcode values between products, no identical image files and no images with identical decoded pixels. Different flavors, formulations and product types are separate products. Front/back/label views of one product are intentionally retained together. There is only one dataset copy here; collection caches, candidate products, preview sheets, OCR output, scripts and duplicate archives have been removed.

## Minimal Python example

Run this from the `final_dataset` directory to read every product's metadata:

```python
import json
from pathlib import Path

for category in ('food', 'body_care'):
    for path in sorted(Path(category).glob('*/metadata.json')):
        product = json.loads(path.read_text(encoding='utf-8'))
        print(product['product_id'], product['product_name'])
        for image in product['images']:
            image_path = path.parent / image['file']
            print(image_path, image['views'], image['source_image_url'])
```
