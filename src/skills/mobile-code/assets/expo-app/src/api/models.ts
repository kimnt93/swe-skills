// Response types. With a real API, generate them (`npm run api:types`) instead of writing them by hand.
export interface Product {
  id: string;
  name: string;
  price: string; // a decimal string with two places: never a number
  currency: string;
}

export interface Quote {
  total: string;
  discount: string;
  currency: string;
}
