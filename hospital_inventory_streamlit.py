"""
Hospital Inventory System (Streamlit + Supabase)

How to use:
1. Create a Supabase project at https://app.supabase.com and get your SUPABASE_URL and SUPABASE_KEY (service role key or anon key with proper RLS).
2. In your Supabase SQL editor, run the provided SQL (below) to create the tables.
3. Create a .env file in the same folder as this script with:
   SUPABASE_URL="your-supabase-url"
   SUPABASE_KEY="your-supabase-key"
4. Install dependencies:
   pip install streamlit supabase python-dotenv pandas
5. Run locally:
   streamlit run hospital_inventory_streamlit.py

Supabase table SQL (run once in Supabase SQL editor):

-- Categories
CREATE TABLE IF NOT EXISTS categories (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL UNIQUE,
  description text
);

-- Locations (e.g., Pharmacy, ER, OR)
CREATE TABLE IF NOT EXISTS locations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL UNIQUE
);

-- Items (inventory master)
CREATE TABLE IF NOT EXISTS items (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  sku text UNIQUE,
  name text NOT NULL,
  category_id uuid REFERENCES categories(id) ON DELETE SET NULL,
  location_id uuid REFERENCES locations(id) ON DELETE SET NULL,
  quantity integer NOT NULL DEFAULT 0,
  unit text,
  notes text,
  created_at timestamptz DEFAULT now()
);

-- Transactions (stock in/out)
CREATE TABLE IF NOT EXISTS transactions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  item_id uuid REFERENCES items(id) ON DELETE CASCADE,
  change integer NOT NULL,
  type text CHECK (type IN ('IN','OUT')),
  reference text,
  performed_by text,
  created_at timestamptz DEFAULT now()
);
"""

import os
from supabase import create_client, Client
from dotenv import load_dotenv
import streamlit as st
import pandas as pd
from typing import Optional

load_dotenv()
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
if not SUPABASE_URL or not SUPABASE_KEY:
    st.error("Please set SUPABASE_URL and SUPABASE_KEY in your .env file")
    st.stop()

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

st.set_page_config(page_title="Hospital Inventory", layout="wide")
st.title("Hospital Inventory System — Streamlit + Supabase")

# Helper functions
def fetch_table(table: str, select: str = "*") -> pd.DataFrame:
    try:
        res = supabase.table(table).select(select).execute()
        return pd.DataFrame(res.data) if res.data else pd.DataFrame()
    except Exception as e:
        st.error(f"Error fetching {table}: {e}")
        return pd.DataFrame()

def upsert_item(data: dict) -> Optional[dict]:
    try:
        res = supabase.table('items').upsert(data, on_conflict='id').execute()
        return res.data if res.data else None
    except Exception as e:
        st.error(f"Error saving item: {e}")
        return None

def record_transaction(item_id: str, change: int, tx_type: str, reference: str, performed_by: str) -> bool:
    try:
        tx = {
            "item_id": item_id,
            "change": change,
            "type": tx_type,
            "reference": reference,
            "performed_by": performed_by
        }
        supabase.table('transactions').insert(tx).execute()

        # update item quantity
        item = supabase.table('items').select('quantity').eq('id', item_id).execute()
        if not item.data:
            st.error("Item not found when updating quantity")
            return False
        new_qty = (item.data[0]['quantity'] or 0) + change
        supabase.table('items').update({'quantity': new_qty}).eq('id', item_id).execute()
        return True
    except Exception as e:
        st.error(f"Transaction error: {e}")
        return False

def get_or_create_category(name: str) -> Optional[str]:
    """Get existing category ID or create new one"""
    try:
        # First try to find existing category
        cat_res = supabase.table('categories').select('id').eq('name', name).execute()
        if cat_res.data and len(cat_res.data) > 0:
            category_id = cat_res.data[0]['id']
            st.info(f"Found existing category: {name} (ID: {category_id})")
            return category_id
        
        # If not found, create new category
        st.info(f"Creating new category: {name}")
        # Use insert without select first, then fetch the created record
        insert_res = supabase.table('categories').insert({'name': name}).execute()
        if insert_res.data and len(insert_res.data) > 0:
            category_id = insert_res.data[0]['id']
            st.success(f"Created category: {name} (ID: {category_id})")
            return category_id
        else:
            # Try alternative approach - insert and then fetch
            supabase.table('categories').insert({'name': name}).execute()
            cat_res = supabase.table('categories').select('id').eq('name', name).execute()
            if cat_res.data and len(cat_res.data) > 0:
                category_id = cat_res.data[0]['id']
                st.success(f"Created category (alt method): {name} (ID: {category_id})")
                return category_id
            st.error(f"Failed to create category: {name}")
            return None
    except Exception as e:
        st.error(f"Error with category '{name}': {e}")
        return None

def get_or_create_location(name: str) -> Optional[str]:
    """Get existing location ID or create new one"""
    try:
        # First try to find existing location
        loc_res = supabase.table('locations').select('id').eq('name', name).execute()
        if loc_res.data and len(loc_res.data) > 0:
            location_id = loc_res.data[0]['id']
            st.info(f"Found existing location: {name} (ID: {location_id})")
            return location_id
        
        # If not found, create new location
        st.info(f"Creating new location: {name}")
        # Use insert without select first, then fetch the created record
        insert_res = supabase.table('locations').insert({'name': name}).execute()
        if insert_res.data and len(insert_res.data) > 0:
            location_id = insert_res.data[0]['id']
            st.success(f"Created location: {name} (ID: {location_id})")
            return location_id
        else:
            # Try alternative approach - insert and then fetch
            supabase.table('locations').insert({'name': name}).execute()
            loc_res = supabase.table('locations').select('id').eq('name', name).execute()
            if loc_res.data and len(loc_res.data) > 0:
                location_id = loc_res.data[0]['id']
                st.success(f"Created location (alt method): {name} (ID: {location_id})")
                return location_id
            st.error(f"Failed to create location: {name}")
            return None
    except Exception as e:
        st.error(f"Error with location '{name}': {e}")
        return None

# Sidebar: quick actions
st.sidebar.header("Quick Actions")
page = st.sidebar.radio("Go to", ["Dashboard", "Manage Items", "Transactions", "Settings"])

if page == "Dashboard":
    st.header("Inventory Dashboard")
    
    # Use fallback method since joins are tricky - fetch separately and combine
    try:
        # Fetch all items
        items_res = supabase.table('items').select('*').execute()
        
        if items_res.data:
            items_df = pd.DataFrame(items_res.data)
            st.metric("Total SKUs", len(items_df))
            
            # Fetch categories and locations separately
            categories_res = supabase.table('categories').select('*').execute()
            locations_res = supabase.table('locations').select('*').execute()
            
            # Create lookup dictionaries
            cat_lookup = {}
            if categories_res.data:
                for cat in categories_res.data:
                    cat_lookup[cat['id']] = cat['name']
            
            loc_lookup = {}
            if locations_res.data:
                for loc in locations_res.data:
                    loc_lookup[loc['id']] = loc['name']
            
            # Process the data to add readable names
            display_data = []
            for item in items_res.data:
                row = {
                    'sku': item.get('sku'),
                    'name': item.get('name'),
                    'quantity': item.get('quantity'),
                    'unit': item.get('unit'),
                    'category': cat_lookup.get(item.get('category_id'), 'None'),
                    'location': loc_lookup.get(item.get('location_id'), 'None'),
                    'notes': item.get('notes')
                }
                display_data.append(row)
            
            display_df = pd.DataFrame(display_data)
            st.dataframe(display_df)
        else:
            st.info("No items found. Add items in Manage Items.")
            
    except Exception as e:
        st.error(f"Error loading dashboard with joins: {e}")
        # Fallback to basic query
        items_df = fetch_table('items')
        if not items_df.empty:
            st.metric("Total SKUs", len(items_df))
            
            # Manually fetch category and location names for better display
            categories_df = fetch_table('categories')
            locations_df = fetch_table('locations')
            
            # Create lookup dictionaries
            cat_lookup = dict(zip(categories_df['id'], categories_df['name'])) if not categories_df.empty else {}
            loc_lookup = dict(zip(locations_df['id'], locations_df['name'])) if not locations_df.empty else {}
            
            # Add readable names
            items_df['category'] = items_df['category_id'].map(cat_lookup)
            items_df['location'] = items_df['location_id'].map(loc_lookup)
            
            display_cols = ['sku', 'name', 'quantity', 'unit', 'category', 'location']
            st.dataframe(items_df[display_cols])
        else:
            st.info("No items found. Add items in Manage Items.")

elif page == "Manage Items":
    st.header("Manage Items")
    cols = st.columns(2)
    with cols[0]:
        st.subheader("Add / Update Item")
        sku = st.text_input("SKU")
        name = st.text_input("Name")
        category = st.text_input("Category")
        location = st.text_input("Location")
        unit = st.text_input("Unit (e.g., pcs, box)")
        qty = st.number_input("Quantity", value=0, step=1)
        notes = st.text_area("Notes")
        
        # Save Item logic
        if st.button("Save Item"):
            if not name.strip():
                st.error("Item name is required")
            else:
                try:
                    # Handle category
                    category_id = None
                    if category and category.strip():
                        st.write(f"Processing category: '{category.strip()}'")
                        category_id = get_or_create_category(category.strip())
                        st.write(f"Category ID result: {category_id}")

                    # Handle location
                    location_id = None
                    if location and location.strip():
                        st.write(f"Processing location: '{location.strip()}'")
                        location_id = get_or_create_location(location.strip())
                        st.write(f"Location ID result: {location_id}")

                    data = {
                        "sku": sku.strip() if sku else None,
                        "name": name.strip(),
                        "category_id": category_id,
                        "location_id": location_id,
                        "quantity": int(qty),
                        "unit": unit.strip() if unit else None,
                        "notes": notes.strip() if notes else None
                    }

                    st.write("Data to insert:", data)  # Debug output

                    # Check if SKU already exists (for update vs insert)
                    existing_item = None
                    if data['sku']:
                        existing_res = supabase.table('items').select('*').eq('sku', data['sku']).execute()
                        if existing_res.data and len(existing_res.data) > 0:
                            existing_item = existing_res.data[0]

                    if existing_item:
                        # Update existing item
                        result = supabase.table('items').update(data).eq('id', existing_item['id']).execute()
                        if result.data:
                            st.success(f"Item '{data['name']}' updated successfully!")
                            st.write("Updated data:", result.data[0])
                        else:
                            st.error("Failed to update item")
                    else:
                        # Insert new item
                        result = supabase.table('items').insert(data).execute()
                        if result.data:
                            st.success(f"Item '{data['name']}' created successfully!")
                            st.write("Inserted data:", result.data[0])
                        else:
                            st.error("Failed to save item - no data returned")
                    
                    # Clear form and refresh
                    if result.data:
                        st.rerun()
                        
                except Exception as e:
                    st.error(f"Error saving item: {e}")

    with cols[1]:
        st.subheader("Existing Items")
        items = fetch_table('items')
        if not items.empty:
            st.dataframe(items)
        else:
            st.info("No items yet.")

elif page == "Transactions":
    st.header("Stock Transactions")
    items = fetch_table('items')
    if items.empty:
        st.info("No items to transact on. Please add items first.")
    else:
        # Create better item selection display
        item_options = []
        for _, item in items.iterrows():
            display_text = f"{item['name']} (SKU: {item.get('sku', 'N/A')}) | Current qty: {item['quantity']}"
            item_options.append(display_text)
        
        selected_display = st.selectbox("Select item", item_options)
        
        # Extract item name to find the row
        item_name = selected_display.split(' (SKU:')[0]
        item_row = items[items['name'] == item_name].iloc[0]
        
        change_type = st.radio("Transaction Type", ['IN', 'OUT'])
        amt = st.number_input("Amount", min_value=1, value=1, step=1)
        ref = st.text_input("Reference (e.g., PO#, invoice)")
        user = st.text_input("Performed by")
        
        if st.button('Record Transaction'):
            if not user.strip():
                st.error("'Performed by' field is required")
            else:
                change = int(amt) if change_type == 'IN' else -int(amt)
                ok = record_transaction(item_row['id'], change, change_type, ref, user)
                if ok:
                    st.success('Transaction recorded successfully!')
                    st.rerun()  # Refresh to show updated quantities

elif page == "Settings":
    st.header("Settings")
    st.write("Supabase URL: ", SUPABASE_URL)
    
    if st.button('Test DB Connection'):
        try:
            test = supabase.table('items').select('id').limit(1).execute()
            st.success('Database connection is working!')
        except Exception as e:
            st.error(f"Connection test failed: {e}")
    
    st.subheader("Database Tables Status")
    tables = ['categories', 'locations', 'items', 'transactions']
    for table in tables:
        try:
            result = supabase.table(table).select('*').limit(1).execute()
            st.success(f"✅ {table} table is accessible")
        except Exception as e:
            st.error(f"❌ {table} table error: {e}")


# End of file