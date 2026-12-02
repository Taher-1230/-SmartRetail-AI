import type {
  AppDataState,
  PaymentMethod,
  Product,
  ProductCategory,
  StockAdjustment,
  StoreSettings,
  Transaction,
  TransactionItem,
} from '@/types'
import { generateInvoiceNumber } from '@/utils/calculations'

export const DEFAULT_STORE_SETTINGS: StoreSettings = {
  storeName: 'Shree Ganesh Emporium & Bags',
  ownerName: 'Rajesh Sharma',
  gstin: '27AABCS1429B1Z5',
  address: 'Shop 14, Linking Road Market, Bandra West',
  city: 'Mumbai, Maharashtra 400050',
  phone: '+91 98204 51290',
  email: 'contact@shreeganeshemporium.in',
  defaultReorderThreshold: 8,
  gstRatePercent: 12,
}

interface SeedProductSpec {
  id: string
  name: string
  sku: string
  barcode: string
  category: ProductCategory
  brand: string
  colour: string
  size: string
  purchasePrice: number
  sellingPrice: number
  stockQuantity: number
  reorderThreshold: number
}

const SEED_PRODUCTS: SeedProductSpec[] = [
  // 1. Travelling Bags (6)
  {
    id: 'prod-01',
    name: 'Skyline Hardside Cabin Trolley',
    sku: 'SR-TB-001',
    barcode: '8901425001012',
    category: 'Travelling Bags',
    brand: 'Skybags',
    colour: 'Midnight Blue',
    size: '55 cm (Cabin)',
    purchasePrice: 2450,
    sellingPrice: 3699,
    stockQuantity: 14,
    reorderThreshold: 6,
  },
  {
    id: 'prod-02',
    name: 'Safari Polycarbonate Check-In Suitcase',
    sku: 'SR-TB-002',
    barcode: '8901425001029',
    category: 'Travelling Bags',
    brand: 'Safari',
    colour: 'Charcoal Black',
    size: '75 cm (Large)',
    purchasePrice: 3800,
    sellingPrice: 5499,
    stockQuantity: 4, // Low stock
    reorderThreshold: 6,
  },
  {
    id: 'prod-03',
    name: 'Wildcraft Trailblazer Rucksack',
    sku: 'SR-TB-003',
    barcode: '8901425001036',
    category: 'Travelling Bags',
    brand: 'Wildcraft',
    colour: 'Olive Green',
    size: '55 Litres',
    purchasePrice: 1850,
    sellingPrice: 2799,
    stockQuantity: 19,
    reorderThreshold: 8,
  },
  {
    id: 'prod-04',
    name: 'American Tourister Fizz Laptop Backpack',
    sku: 'SR-TB-004',
    barcode: '8901425001043',
    category: 'Travelling Bags',
    brand: 'American Tourister',
    colour: 'Slate Grey',
    size: '32 Litres',
    purchasePrice: 1120,
    sellingPrice: 1799,
    stockQuantity: 28,
    reorderThreshold: 10,
  },
  {
    id: 'prod-05',
    name: 'Aristocrat Weekender Duffel Bag',
    sku: 'SR-TB-005',
    barcode: '8901425001050',
    category: 'Travelling Bags',
    brand: 'Aristocrat',
    colour: 'Maroon',
    size: '45 cm',
    purchasePrice: 890,
    sellingPrice: 1399,
    stockQuantity: 0, // Out of stock
    reorderThreshold: 8,
  },
  {
    id: 'prod-06',
    name: 'Voyager 6-Piece Travel Packing Cube Set',
    sku: 'SR-TB-006',
    barcode: '8901425001067',
    category: 'Travelling Bags',
    brand: 'Aristocrat',
    colour: 'Teal',
    size: 'Set of 6',
    purchasePrice: 340,
    sellingPrice: 599,
    stockQuantity: 32,
    reorderThreshold: 10,
  },

  // 2. Handbags (6)
  {
    id: 'prod-07',
    name: 'Lavie Structured Work Tote',
    sku: 'SR-HB-001',
    barcode: '8901425002019',
    category: 'Handbags',
    brand: 'Lavie',
    colour: 'Tan Brown',
    size: 'Medium',
    purchasePrice: 1180,
    sellingPrice: 1899,
    stockQuantity: 22,
    reorderThreshold: 8,
  },
  {
    id: 'prod-08',
    name: 'Caprese Quilted Chain Sling Bag',
    sku: 'SR-HB-002',
    barcode: '8901425002026',
    category: 'Handbags',
    brand: 'Caprese',
    colour: 'Blush Pink',
    size: 'Compact',
    purchasePrice: 920,
    sellingPrice: 1499,
    stockQuantity: 5, // Low stock
    reorderThreshold: 8,
  },
  {
    id: 'prod-09',
    name: 'Baggit Everyday Hobo Shoulder Bag',
    sku: 'SR-HB-003',
    barcode: '8901425002033',
    category: 'Handbags',
    brand: 'Baggit',
    colour: 'Ivory Cream',
    size: 'Large',
    purchasePrice: 1050,
    sellingPrice: 1699,
    stockQuantity: 17,
    reorderThreshold: 7,
  },
  {
    id: 'prod-10',
    name: 'Zouk Printed Vegan Office Handbag',
    sku: 'SR-HB-004',
    barcode: '8901425002040',
    category: 'Handbags',
    brand: 'Zouk',
    colour: 'Ikat Indigo',
    size: 'Medium',
    purchasePrice: 1290,
    sellingPrice: 2099,
    stockQuantity: 15,
    reorderThreshold: 6,
  },
  {
    id: 'prod-11',
    name: 'Hidesign Classic Leather Satchel',
    sku: 'SR-HB-005',
    barcode: '8901425002057',
    category: 'Handbags',
    brand: 'Hidesign',
    colour: 'Cognac',
    size: 'Medium',
    purchasePrice: 2650,
    sellingPrice: 4199,
    stockQuantity: 3, // Low stock
    reorderThreshold: 5,
  },
  {
    id: 'prod-12',
    name: 'Caprese Evening Fold-Over Clutch',
    sku: 'SR-HB-006',
    barcode: '8901425002064',
    category: 'Handbags',
    brand: 'Caprese',
    colour: 'Champagne Gold',
    size: 'Small',
    purchasePrice: 680,
    sellingPrice: 1149,
    stockQuantity: 0, // Out of stock
    reorderThreshold: 6,
  },

  // 3. Men's Accessories (5)
  {
    id: 'prod-13',
    name: 'Woodland Reversible Leather Belt',
    sku: 'SR-MA-001',
    barcode: '8901425003016',
    category: "Men's Accessories",
    brand: 'Woodland',
    colour: 'Black / Brown',
    size: '34–40 Waist',
    purchasePrice: 540,
    sellingPrice: 899,
    stockQuantity: 34,
    reorderThreshold: 12,
  },
  {
    id: 'prod-14',
    name: 'Titan Classic Bi-Fold Leather Wallet',
    sku: 'SR-MA-002',
    barcode: '8901425003023',
    category: "Men's Accessories",
    brand: 'Titan',
    colour: 'Espresso Brown',
    size: 'Standard',
    purchasePrice: 620,
    sellingPrice: 1099,
    stockQuantity: 26,
    reorderThreshold: 10,
  },
  {
    id: 'prod-15',
    name: 'Park Avenue Jacquard Silk Tie & Pocket Square',
    sku: 'SR-MA-003',
    barcode: '8901425003030',
    category: "Men's Accessories",
    brand: 'Park Avenue',
    colour: 'Royal Navy',
    size: 'Free Size',
    purchasePrice: 450,
    sellingPrice: 799,
    stockQuantity: 6, // Low stock
    reorderThreshold: 8,
  },
  {
    id: 'prod-16',
    name: 'WildHorn RFID Passport & Card Holder',
    sku: 'SR-MA-004',
    barcode: '8901425003047',
    category: "Men's Accessories",
    brand: 'WildHorn',
    colour: 'Tan',
    size: 'Compact',
    purchasePrice: 360,
    sellingPrice: 649,
    stockQuantity: 29,
    reorderThreshold: 10,
  },
  {
    id: 'prod-17',
    name: 'Fastrack Polarised Aviator Sunglasses',
    sku: 'SR-MA-005',
    barcode: '8901425003054',
    category: "Men's Accessories",
    brand: 'Fastrack',
    colour: 'Gunmetal Black',
    size: '58 mm',
    purchasePrice: 780,
    sellingPrice: 1299,
    stockQuantity: 11,
    reorderThreshold: 8,
  },

  // 4. Wedding Merchandise (6)
  {
    id: 'prod-18',
    name: 'Bridal Zardozi Embroidered Potli Bag',
    sku: 'SR-WM-001',
    barcode: '8901425004013',
    category: 'Wedding Merchandise',
    brand: 'Vastra Kala',
    colour: 'Crimson Red',
    size: 'Medium',
    purchasePrice: 480,
    sellingPrice: 899,
    stockQuantity: 25,
    reorderThreshold: 10,
  },
  {
    id: 'prod-19',
    name: 'Designer Dulhan Kundan Bridal Clutch',
    sku: 'SR-WM-002',
    barcode: '8901425004020',
    category: 'Wedding Merchandise',
    brand: 'Vastra Kala',
    colour: 'Antique Gold',
    size: 'Standard',
    purchasePrice: 760,
    sellingPrice: 1349,
    stockQuantity: 4, // Low stock
    reorderThreshold: 8,
  },
  {
    id: 'prod-20',
    name: 'Velvet Sherwani Brooch & Kalgi Set',
    sku: 'SR-WM-003',
    barcode: '8901425004037',
    category: 'Wedding Merchandise',
    brand: 'Rajwada',
    colour: 'Maroon & Gold',
    size: 'Free Size',
    purchasePrice: 390,
    sellingPrice: 699,
    stockQuantity: 18,
    reorderThreshold: 8,
  },
  {
    id: 'prod-21',
    name: 'Premium Foil Shagun Envelope Pack',
    sku: 'SR-WM-004',
    barcode: '8901425004044',
    category: 'Wedding Merchandise',
    brand: 'Shubh Milan',
    colour: 'Assorted Pastel',
    size: 'Pack of 10',
    purchasePrice: 120,
    sellingPrice: 249,
    stockQuantity: 48,
    reorderThreshold: 15,
  },
  {
    id: 'prod-22',
    name: 'Royal Groom Pearl Sehra & Mala Set',
    sku: 'SR-WM-005',
    barcode: '8901425004051',
    category: 'Wedding Merchandise',
    brand: 'Rajwada',
    colour: 'Off-White & Gold',
    size: 'Free Size',
    purchasePrice: 850,
    sellingPrice: 1499,
    stockQuantity: 0, // Out of stock
    reorderThreshold: 5,
  },
  {
    id: 'prod-23',
    name: 'Satin Saree & Trousseau Cover Set',
    sku: 'SR-WM-006',
    barcode: '8901425004068',
    category: 'Wedding Merchandise',
    brand: 'Shubh Milan',
    colour: 'Rose Pink',
    size: 'Set of 5',
    purchasePrice: 410,
    sellingPrice: 749,
    stockQuantity: 21,
    reorderThreshold: 8,
  },

  // 5. Decorative Products (5)
  {
    id: 'prod-24',
    name: 'Hammered Brass Urli Bowl with Diyas',
    sku: 'SR-DP-001',
    barcode: '8901425005010',
    category: 'Decorative Products',
    brand: 'Moradabad Craft',
    colour: 'Antique Brass',
    size: '12 Inch',
    purchasePrice: 740,
    sellingPrice: 1299,
    stockQuantity: 16,
    reorderThreshold: 6,
  },
  {
    id: 'prod-25',
    name: 'Handcrafted Marigold & Pearl Toran',
    sku: 'SR-DP-002',
    barcode: '8901425005027',
    category: 'Decorative Products',
    brand: 'Utsav Decor',
    colour: 'Saffron & Yellow',
    size: '36 Inch Door',
    purchasePrice: 220,
    sellingPrice: 449,
    stockQuantity: 36,
    reorderThreshold: 12,
  },
  {
    id: 'prod-26',
    name: 'Rajasthani Mirror-Work Wall Hanging Pair',
    sku: 'SR-DP-003',
    barcode: '8901425005034',
    category: 'Decorative Products',
    brand: 'Jaipur Artisans',
    colour: 'Multicolour',
    size: '24 Inch',
    purchasePrice: 310,
    sellingPrice: 599,
    stockQuantity: 5, // Low stock
    reorderThreshold: 8,
  },
  {
    id: 'prod-27',
    name: 'Handpainted Terracotta Diya Gift Box',
    sku: 'SR-DP-004',
    barcode: '8901425005041',
    category: 'Decorative Products',
    brand: 'Utsav Decor',
    colour: 'Terracotta & Gold',
    size: 'Box of 12',
    purchasePrice: 165,
    sellingPrice: 349,
    stockQuantity: 42,
    reorderThreshold: 15,
  },
  {
    id: 'prod-28',
    name: 'Moroccan Cutwork Metal Table Lantern',
    sku: 'SR-DP-005',
    barcode: '8901425005058',
    category: 'Decorative Products',
    brand: 'Moradabad Craft',
    colour: 'Copper Gold',
    size: '10 Inch',
    purchasePrice: 430,
    sellingPrice: 799,
    stockQuantity: 13,
    reorderThreshold: 6,
  },

  // 6. Festive & Gift Combos (4)
  {
    id: 'prod-29',
    name: 'Executive Men Gift Box (Wallet + Belt)',
    sku: 'SR-FG-001',
    barcode: '8901425006017',
    category: 'Festive & Gift Combos',
    brand: 'Titan',
    colour: 'Dark Brown',
    size: 'Gift Box',
    purchasePrice: 1090,
    sellingPrice: 1849,
    stockQuantity: 15,
    reorderThreshold: 6,
  },
  {
    id: 'prod-30',
    name: 'Wedding Return Gift Silk Potli Trio',
    sku: 'SR-FG-002',
    barcode: '8901425006024',
    category: 'Festive & Gift Combos',
    brand: 'Vastra Kala',
    colour: 'Assorted Jewel',
    size: 'Pack of 3',
    purchasePrice: 520,
    sellingPrice: 949,
    stockQuantity: 7, // Low stock
    reorderThreshold: 10,
  },
  {
    id: 'prod-31',
    name: 'Shubh Griha Festive Decor Combo',
    sku: 'SR-FG-003',
    barcode: '8901425006031',
    category: 'Festive & Gift Combos',
    brand: 'Utsav Decor',
    colour: 'Gold & Saffron',
    size: 'Toran + 12 Diyas',
    purchasePrice: 350,
    sellingPrice: 649,
    stockQuantity: 23,
    reorderThreshold: 8,
  },
  {
    id: 'prod-32',
    name: 'Frequent Flyer Travel Organiser Combo',
    sku: 'SR-FG-004',
    barcode: '8901425006048',
    category: 'Festive & Gift Combos',
    brand: 'WildHorn',
    colour: 'Navy Blue',
    size: 'Passport + Cubes',
    purchasePrice: 640,
    sellingPrice: 1099,
    stockQuantity: 18,
    reorderThreshold: 8,
  },
]

const CUSTOMER_NAMES = [
  'Aarav Mehta',
  'Priya Nair',
  'Rohan Kulkarni',
  'Sneha Deshmukh',
  'Vikram Patel',
  'Ananya Iyer',
  'Siddharth Joshi',
  'Kavita Malhotra',
  'Nikhil Verma',
  'Pooja Agarwal',
  'Manish Tiwari',
  'Divya Krishnan',
  'Walk-in Customer',
  'Ritu Bansal',
  'Karan Kapoor',
]

const PAYMENT_METHODS: PaymentMethod[] = ['UPI', 'Card', 'Cash', 'UPI', 'UPI', 'Card', 'Cash']

// Deterministic basket templates so Market Basket pairs and category volumes reflect realistic shopping behavior
const BASKET_TEMPLATES: Array<{ indices: number[]; weight: number }> = [
  { indices: [0, 5], weight: 10 }, // Cabin Trolley + Packing Cubes
  { indices: [1, 15], weight: 6 }, // Check-In Suitcase + Passport Holder
  { indices: [2, 3], weight: 5 }, // Rucksack + Laptop Backpack
  { indices: [6, 7], weight: 8 }, // Lavie Tote + Caprese Sling
  { indices: [17, 20], weight: 12 }, // Bridal Potli + Shagun Envelopes
  { indices: [18, 17], weight: 7 }, // Dulhan Clutch + Bridal Potli
  { indices: [19, 20], weight: 7 }, // Sherwani Brooch + Shagun Envelopes
  { indices: [23, 24], weight: 11 }, // Brass Urli + Marigold Toran
  { indices: [24, 26], weight: 10 }, // Marigold Toran + Terracotta Diyas
  { indices: [12, 13], weight: 9 }, // Leather Belt + Bi-Fold Wallet
  { indices: [28, 14], weight: 6 }, // Men Gift Box + Silk Tie
  { indices: [9, 10], weight: 5 }, // Zouk Office Handbag + Hidesign Satchel
  { indices: [22, 20], weight: 8 }, // Saree Cover Set + Shagun Envelopes
  { indices: [25, 27], weight: 6 }, // Mirror Wall Hanging + Metal Lantern
  { indices: [29, 20], weight: 8 }, // Return Gift Potli Trio + Shagun Envelopes
  { indices: [30, 23], weight: 7 }, // Festive Decor Combo + Brass Urli
  { indices: [31, 0], weight: 6 }, // Travel Organiser Combo + Cabin Trolley
  { indices: [16, 13], weight: 6 }, // Aviator Sunglasses + Leather Wallet
]

/**
 * Simple deterministic PRNG so demo data is stable across resets.
 */
function createSeededRandom(seed: number) {
  let state = seed % 2147483647
  if (state <= 0) state += 2147483646
  return () => {
    state = (state * 16807) % 2147483647
    return (state - 1) / 2147483646
  }
}

export function createInitialAppData(referenceNow = new Date()): AppDataState {
  const rand = createSeededRandom(20261201)
  const createdBaseIso = new Date(referenceNow.getTime() - 95 * 24 * 60 * 60 * 1000).toISOString()

  const products: Product[] = SEED_PRODUCTS.map((item) => ({
    ...item,
    createdAt: createdBaseIso,
    updatedAt: referenceNow.toISOString(),
  }))

  const transactions: Transaction[] = []

  // Generate 90 days of historical transactions anchored to referenceNow
  for (let daysAgo = 89; daysAgo >= 0; daysAgo--) {
    const dayDate = new Date(referenceNow)
    dayDate.setDate(dayDate.getDate() - daysAgo)
    const dayOfWeek = dayDate.getDay() // 0 Sun, 6 Sat
    const isWeekend = dayOfWeek === 0 || dayOfWeek === 6
    const festiveBoost = daysAgo < 21 ? 1 : 0 // recent wedding/festive season uplift

    const txnCountForDay = isWeekend
      ? 2 + Math.floor(rand() * 2) + festiveBoost
      : 1 + Math.floor(rand() * 2)

    for (let j = 0; j < txnCountForDay; j++) {
      const txnDate = new Date(dayDate)
      txnDate.setHours(10 + Math.floor(rand() * 11), Math.floor(rand() * 60), Math.floor(rand() * 60), 0)
      if (txnDate.getTime() > referenceNow.getTime()) {
        txnDate.setTime(referenceNow.getTime() - (j + 1) * 45 * 60 * 1000)
      }

      const template = BASKET_TEMPLATES[Math.floor(rand() * BASKET_TEMPLATES.length)]
      const items: TransactionItem[] = []
      const usedIndices = new Set<number>(template.indices)

      // Occasionally add a 3rd complementary item
      if (rand() > 0.65) {
        usedIndices.add(Math.floor(rand() * products.length))
      }

      usedIndices.forEach((prodIdx) => {
        const prod = products[prodIdx]
        const quantity = prod.sellingPrice < 700 && rand() > 0.45 ? 2 : 1
        const discountRate = rand() > 0.72 ? 0.05 : 0
        const grossLine = prod.sellingPrice * quantity
        const discountAmount = Math.round(grossLine * discountRate)
        const lineTotal = grossLine - discountAmount

        items.push({
          productId: prod.id,
          productName: prod.name,
          sku: prod.sku,
          category: prod.category,
          quantity,
          unitPrice: prod.sellingPrice,
          unitCost: prod.purchasePrice,
          discountAmount,
          lineTotal,
        })
      })

      const subtotal = items.reduce((sum, item) => sum + item.unitPrice * item.quantity, 0)
      const discountTotal = items.reduce((sum, item) => sum + item.discountAmount, 0)
      const netBeforeTax = subtotal - discountTotal
      const taxAmount = Math.round(netBeforeTax * 0.12)
      const totalAmount = netBeforeTax + taxAmount
      const totalCost = items.reduce((sum, item) => sum + item.unitCost * item.quantity, 0)
      const grossProfit = netBeforeTax - totalCost

      const customerName = CUSTOMER_NAMES[Math.floor(rand() * CUSTOMER_NAMES.length)]
      const paymentMethod = PAYMENT_METHODS[Math.floor(rand() * PAYMENT_METHODS.length)]

      transactions.push({
        id: `txn-${String(transactions.length + 1).padStart(4, '0')}`,
        invoiceNumber: generateInvoiceNumber(transactions.length, txnDate),
        createdAt: txnDate.toISOString(),
        customerName,
        paymentMethod,
        items,
        subtotal,
        discountTotal,
        taxAmount,
        totalAmount,
        grossProfit,
        cashierName: rand() > 0.35 ? 'Rajesh Sharma' : 'Neha Kapoor',
      })
    }
  }

  // Sort newest first
  transactions.sort((a, b) => new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime())

  const stockAdjustments: StockAdjustment[] = [
    {
      id: 'adj-001',
      productId: 'prod-01',
      productName: 'Skyline Hardside Cabin Trolley',
      sku: 'SR-TB-001',
      previousQuantity: 6,
      quantityChange: 8,
      newQuantity: 14,
      reason: 'Supplier restock received (Mumbai Distributor)',
      adjustedBy: 'Rajesh Sharma',
      createdAt: new Date(referenceNow.getTime() - 6 * 24 * 60 * 60 * 1000).toISOString(),
    },
    {
      id: 'adj-002',
      productId: 'prod-05',
      productName: 'Aristocrat Weekender Duffel Bag',
      sku: 'SR-TB-005',
      previousQuantity: 2,
      quantityChange: -2,
      newQuantity: 0,
      reason: 'Damaged zipper batch returned to vendor',
      adjustedBy: 'Rajesh Sharma',
      createdAt: new Date(referenceNow.getTime() - 4 * 24 * 60 * 60 * 1000).toISOString(),
    },
    {
      id: 'adj-003',
      productId: 'prod-18',
      productName: 'Bridal Zardozi Embroidered Potli Bag',
      sku: 'SR-WM-001',
      previousQuantity: 10,
      quantityChange: 15,
      newQuantity: 25,
      reason: 'Wedding season inventory replenishment',
      adjustedBy: 'Neha Kapoor',
      createdAt: new Date(referenceNow.getTime() - 3 * 24 * 60 * 60 * 1000).toISOString(),
    },
    {
      id: 'adj-004',
      productId: 'prod-12',
      productName: 'Caprese Evening Fold-Over Clutch',
      sku: 'SR-HB-006',
      previousQuantity: 1,
      quantityChange: -1,
      newQuantity: 0,
      reason: 'Display piece marked damaged during audit',
      adjustedBy: 'Rajesh Sharma',
      createdAt: new Date(referenceNow.getTime() - 2 * 24 * 60 * 60 * 1000).toISOString(),
    },
    {
      id: 'adj-005',
      productId: 'prod-24',
      productName: 'Hammered Brass Urli Bowl with Diyas',
      sku: 'SR-DP-001',
      previousQuantity: 10,
      quantityChange: 6,
      newQuantity: 16,
      reason: 'New Moradabad artisan shipment checked in',
      adjustedBy: 'Neha Kapoor',
      createdAt: new Date(referenceNow.getTime() - 1 * 24 * 60 * 60 * 1000).toISOString(),
    },
  ]

  return {
    products,
    transactions,
    stockAdjustments,
    settings: DEFAULT_STORE_SETTINGS,
    version: 1,
  }
}
