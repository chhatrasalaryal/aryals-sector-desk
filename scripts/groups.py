"""Merge tiny Yahoo industries into sensible bigger groups, so (almost) every stock sits in a ranked sector.
Names not listed here stay as they are. Your data/sector_overrides.json is applied before this."""
MERGE = {
    "Metals & Mining": ["Aluminum", "Copper", "Gold", "Silver", "Other Industrial Metals & Mining",
                        "Other Precious Metals & Mining"],
    "Oil, Gas & Coal": ["Coking Coal", "Thermal Coal", "Oil & Gas E&P", "Oil & Gas Equipment & Services", "Oil & Gas Integrated",
                        "Oil & Gas Drilling", "Oil & Gas Midstream", "Oil & Gas Refining & Marketing",
                        "Utilities - Regulated Gas", "Oil Gas & Consumable Fuels", "Uranium"],
    "Power Utilities": ["Utilities - Regulated Electric", "Utilities - Independent Power Producers", "Utilities - Diversified",
                        "Utilities - Regulated Water", "Utilities", "Power"],
    "Hotels, Travel & Restaurants": ["Restaurants", "Lodging", "Resorts & Casinos", "Travel Services", "Airlines", "Leisure",
                                     "Gambling"],
    "Retail": ["Apparel Retail", "Department Stores", "Specialty Retail", "Discount Stores", "Home Improvement Retail",
               "Internet Retail", "Pharmaceutical Retailers", "Grocery Stores", "Auto & Truck Dealerships"],
    "Media & Internet": ["Entertainment", "Broadcasting", "Publishing", "Advertising Agencies", "Electronic Gaming & Multimedia",
                         "Internet Content & Information", "Media Entertainment & Publication"],
    "Electronics & Semiconductors": ["Electronic Components", "Consumer Electronics", "Electronics & Computer Distribution",
                                     "Computer Hardware", "Semiconductors", "Semiconductor Equipment & Materials",
                                     "Scientific & Technical Instruments"],
    "Insurance": ["Insurance - Life", "Insurance - Diversified", "Insurance - Reinsurance", "Insurance - Property & Casualty",
                  "Insurance - Specialty", "Insurance Brokers"],
    "Real Estate": ["Real Estate - Development", "Real Estate Services", "Real Estate - Diversified", "Realty"],
    "Diagnostics & Medical Devices": ["Diagnostics & Research", "Medical Instruments & Supplies", "Medical Devices",
                                      "Medical Distribution", "Health Information Services", "Healthcare Plans"],
    "Packaged Foods & Farm Products": ["Packaged Foods", "Farm Products", "Food Distribution"],
    "Beverages & Tobacco": ["Beverages - Wineries & Distilleries", "Beverages - Brewers", "Beverages - Non-Alcoholic", "Tobacco"],
    "Logistics, Shipping & Rail": ["Integrated Freight & Logistics", "Marine Shipping", "Railroads", "Trucking",
                                   "Infrastructure Operations", "Airports & Air Services"],
    "Business & Education Services": ["Specialty Business Services", "Education & Training Services",
                                      "Staffing & Employment Services", "Consulting Services", "Security & Protection Services",
                                      "Rental & Leasing Services", "Business Equipment & Supplies", "Personal Services", "Services"],
    "Specialty Industrial Machinery": ["Pollution & Treatment Controls", "Waste Management", "Industrial Distribution"],
    "Paper & Packaging": ["Packaging & Containers", "Paper & Paper Products", "Lumber & Wood Production", "Forest Materials"],
    "Capital Markets & Exchanges": ["Capital Markets", "Financial Data & Stock Exchanges", "Financial Conglomerates"],
    "Apparel & Footwear": ["Apparel Manufacturing", "Footwear & Accessories"],
    "Banks": ["Banks - Regional", "Banks - Diversified"],
    "Information Technology Services": ["Information Technology"],
    "Telecom": ["Telecom Services", "Telecommunication"],
}
_TO = {old: new for new, olds in MERGE.items() for old in olds}


def merge(sectors):
    return {s: _TO.get(g, g) for s, g in sectors.items()}
