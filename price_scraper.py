import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import threading
import pandas as pd
import time
import urllib.parse
import re
from bs4 import BeautifulSoup
from curl_cffi import requests

# --- DISTRIBUTOR DATABASE ---
DISTRIBUTOR_DB = {
    "digikey": {"name": "Digi-Key", "region": "US", "auth": True},
    "mouser": {"name": "Mouser", "region": "US", "auth": True},
    "arrow": {"name": "Arrow", "region": "US", "auth": True},
    "avnetamericas": {"name": "Avnet Americas", "region": "US", "auth": True},
    "futureelectronics": {"name": "Future Electronics", "region": "US", "auth": True},
    "newark": {"name": "Newark", "region": "US", "auth": True},
    "rochester": {"name": "Rochester", "region": "US", "auth": True},
    "tti": {"name": "TTI", "region": "US", "auth": True},
    "sager": {"name": "Sager", "region": "US", "auth": True},
    "masterelectronics": {"name": "Master Electronics", "region": "US", "auth": True},
    "onlinecomponents": {"name": "Onlinecomponents.com", "region": "US", "auth": True},
    "verical": {"name": "Verical", "region": "US", "auth": True},
    
    "avnetabacus": {"name": "Avnet Abacus", "region": "EU", "auth": True},
    "avnetsilica": {"name": "Avnet Silica", "region": "EU", "auth": True},
    "burklinelektronik": {"name": "Bürklin Elektronik", "region": "EU", "auth": True},
    "blumeelektronik": {"name": "Blume Elektronik", "region": "EU", "auth": True},
    "comsiteurope": {"name": "ComSIT Europe", "region": "EU", "auth": True},
    "conradelectronic": {"name": "Conrad Electronic", "region": "EU", "auth": True},
    "ebvelektronik": {"name": "EBV Elektronik", "region": "EU", "auth": True},
    "farnell": {"name": "Farnell", "region": "EU", "auth": True},
    "glyn": {"name": "GLYN", "region": "EU", "auth": True},
    "gudeco": {"name": "GUDECO", "region": "EU", "auth": True},
    "rutronik": {"name": "Rutronik", "region": "EU", "auth": True},
    "schukat": {"name": "Schukat", "region": "EU", "auth": True},
    "ttieurope": {"name": "TTI Europe", "region": "EU", "auth": True},
    "tme": {"name": "TME", "region": "EU", "auth": True},
    "rs": {"name": "RS Components", "region": "EU", "auth": True},

    "lcsc": {"name": "LCSC", "region": "CN", "auth": False},
    "ameya": {"name": "Ameya", "region": "CN", "auth": False},
    "chipnobo": {"name": "ChipNobo", "region": "CN", "auth": True},
    "cytechsystems": {"name": "Cytech Systems", "region": "CN", "auth": True},
    "shengyuelectronics": {"name": "Shengyu Electronics", "region": "CN", "auth": False},
    "unikeyelectronic": {"name": "Unikey Electronic", "region": "CN", "auth": False},
    "winsource": {"name": "Win Source", "region": "CN", "auth": False},
    "wuhanps": {"name": "Wuhan P&S", "region": "CN", "auth": True},
    "senseelectronic": {"name": "Sense Electronic", "region": "CN", "auth": False},

    "chip1exchange": {"name": "Chip 1 Exchange", "region": "GLOBAL", "auth": False},
    "quest": {"name": "Quest", "region": "GLOBAL", "auth": False},
    "macroquest": {"name": "MacroQuest", "region": "GLOBAL", "auth": False},
    "nexgendigital": {"name": "NexGen Digital", "region": "US", "auth": False},
    "sensiblemicro": {"name": "Sensible Micro Corp", "region": "US", "auth": False}
}

# --- SCRAPER LOGIC ---

def is_generic_passive(part_num):
    s = str(part_num).strip().lower().replace(" ", "")
    if re.match(r'^\d+(?:\.\d+)?[umpn]?f$', s): return True
    if re.match(r'^\d+(?:\.\d+)?[krm]$', s): return True
    if re.match(r'^\d+[krm]\d+$', s): return True
    if re.match(r'^\d+(?:\.\d+)?(?:ohm|ohms|\u03a9)$', s): return True
    if re.match(r'^\d+(?:\.\d+)?[umpn]?h$', s): return True
    return False

def search_findchips(part_number, target_qty, allowed_distributors, used_distributors, shipping_fees, max_distributors, log_callback, exact_match=False, allow_partial=False, footprint=None, optimize_tiers=False):
    safe_part_num = urllib.parse.quote(part_number)
    url = f"https://www.findchips.com/search/{safe_part_num}"
    
    try:
        response = requests.get(url, impersonate="chrome110", timeout=15)
        response.raise_for_status()
    except Exception as e:
        log_callback(f"  [!] Error: {e}")
        return []

    soup = BeautifulSoup(response.text, 'html.parser')
    available_inventory = []
    
    distributor_blocks = soup.find_all('div', class_='distributor-results')
    for block in distributor_blocks:
        raw_name = block.get('data-distributor_name', 'Unknown')
        normalized_name = raw_name.lower().replace("-", "").replace(" ", "").replace(".", "")
        
        is_allowed = False
        supplier_region = "GLOBAL"
        for dist_key, is_enabled in allowed_distributors.items():
            if dist_key in normalized_name:
                if is_enabled:
                    is_allowed = True
                    supplier_region = DISTRIBUTOR_DB[dist_key]["region"]
                break
                
        if not is_allowed:
            continue
            
        rows = block.find_all('tr', class_='row')
        for row in rows:
            part_td = row.find('td', class_='td-part')
            found_part = part_td.get_text(strip=True) if part_td else ""
            
            desc_span = row.find('span', class_='td-description')
            description = desc_span.get_text(strip=True) if desc_span else ""
            
            if exact_match and found_part != part_number:
                continue
                
            if footprint:
                footprint_str = str(footprint).strip().lower()
                if footprint_str not in found_part.lower() and footprint_str not in description.lower():
                    continue
            
            stock_td = row.find('td', class_='td-stock')
            stock = 0
            if stock_td:
                stock_str = stock_td.get_text(strip=True).replace(',', '')
                match = re.search(r'\d+', stock_str)
                if match:
                    stock = int(match.group())
            
            if stock <= 0: continue 
            
            link = ""
            buy_btn = row.find('a', class_=lambda c: c and 'buy' in c.lower(), href=True)
            if not buy_btn:
                buy_btn = row.find('a', href=True)
            if buy_btn:
                link = buy_btn['href']
                if link.startswith('//'):
                    link = f"https:{link}"
                elif link.startswith('/'):
                    link = f"https://www.findchips.com{link}"
            
            price_list = row.find('ul', class_='price-list')
            if not price_list: continue 
            
            tiers = []
            for li in price_list.find_all('li'):
                qty_label = li.find('span', class_='label')
                price_val = li.find('span', class_='value')
                if qty_label and price_val:
                    try:
                        t_qty = int(qty_label.get_text(strip=True).replace(',', ''))
                        t_price = float(price_val.get('data-baseprice', 0.0))
                        tiers.append((t_qty, t_price))
                    except ValueError: continue
            
            if not tiers: continue
            tiers.sort(key=lambda x: x[0], reverse=True) 
            
            available_inventory.append({
                "supplier": raw_name,
                "region": supplier_region,
                "stock": stock,
                "tiers": tiers,
                "link": link
            })
                
    if not available_inventory: 
        return []

    purchases = []
    remaining_qty = target_qty
    
    # UNIFIED ADVANCED GREEDY LOOP WITH LOGISTICS PENALTIES
    while remaining_qty > 0 and available_inventory:
        options = []
        
        for idx, inv in enumerate(available_inventory):
            if inv['stock'] <= 0: continue
            if not allow_partial and inv['stock'] < remaining_qty: 
                continue 
                
            possible_buy_qty = min(remaining_qty, inv['stock'])
            
            # Logistics Penalty Logic
            is_new_supplier = inv['supplier'] not in used_distributors
            penalty_fee = 0.0
            
            if is_new_supplier:
                penalty_fee += shipping_fees.get(inv['region'], 0.0)
                # Hard limit constraint: add massive penalty to avoid unless it's the only option
                if max_distributors > 0 and len(used_distributors) >= max_distributors:
                    penalty_fee += 999999.0 
            
            # --- Base Option ---
            exact_price = None
            for t_qty, t_price in inv['tiers']:
                if possible_buy_qty >= t_qty:
                    exact_price = t_price
                    break
                    
            exact_cost = float('inf')
            effective_cost = float('inf')
            
            if exact_price is not None:
                exact_cost = exact_price * possible_buy_qty
                effective_cost = exact_cost + penalty_fee
                options.append({'idx': idx, 'qty': possible_buy_qty, 'price': exact_price, 'cost': exact_cost, 'effective_cost': effective_cost})
                
            # --- Over-buy Option ---
            if optimize_tiers:
                best_overbuy = None
                for t_qty, t_price in inv['tiers']:
                    if t_qty > possible_buy_qty and t_qty <= inv['stock']:
                        overbuy_cost = t_qty * t_price
                        effective_overbuy_cost = overbuy_cost + penalty_fee
                        
                        if overbuy_cost < exact_cost:
                            if best_overbuy is None or effective_overbuy_cost < best_overbuy['effective_cost'] or (effective_overbuy_cost == best_overbuy['effective_cost'] and t_qty < best_overbuy['qty']):
                                best_overbuy = {'idx': idx, 'qty': t_qty, 'price': t_price, 'cost': overbuy_cost, 'effective_cost': effective_overbuy_cost}
                if best_overbuy:
                    options.append(best_overbuy)
                    
        if not options: break
        
        full_options = [o for o in options if o['qty'] >= remaining_qty]
        
        if full_options:
            # Route strictly by lowest *effective* cost (Parts + Logistics)
            best_option = min(full_options, key=lambda x: (x['effective_cost'], x['qty']))
        else:
            if not allow_partial: break
            best_option = min(options, key=lambda x: (x['effective_cost'], -x['qty']))
            
        best_idx = best_option['idx']
        inv_chosen = available_inventory[best_idx]
        
        purchases.append({
            "supplier": inv_chosen['supplier'],
            "region": inv_chosen['region'],
            "price": best_option['price'],
            "qty": best_option['qty'],
            "link": inv_chosen['link']
        })
        
        # Register supplier globally so shipping penalty is dropped for future parts
        used_distributors[inv_chosen['supplier']] = inv_chosen['region']
        
        remaining_qty -= best_option['qty']
        inv_chosen['stock'] -= best_option['qty']
        
    return purchases

def load_smart_bom(filepath):
    df_raw = pd.read_excel(filepath, header=None)
    header_row = -1
    for idx, row in df_raw.iterrows():
        row_vals = [str(x).lower() for x in row.values]
        if any(('part' in v and 'num' in v) for v in row_vals) and any(('qty' in v or 'quantity' in v) for v in row_vals):
            header_row = idx
            break
    if header_row == -1: return None, None, None, None
        
    df = pd.read_excel(filepath, header=header_row)
    part_col = next((col for col in df.columns if 'part' in str(col).lower() and 'num' in str(col).lower()), None)
    qty_col = next((col for col in df.columns if 'qty' in str(col).lower() or 'quantity' in str(col).lower()), None)
    footprint_col = next((col for col in df.columns if 'footprint' in str(col).lower() or 'package' in str(col).lower()), None)
    
    df = df.dropna(subset=[part_col])
    return df, part_col, qty_col, footprint_col


# --- GUI APPLICATION CLASS ---

class BOMScraperApp:
    def __init__(self, root):
        self.root = root
        self.root.title("BOM Pricer & Smart Routing")
        self.root.geometry("850x880")
        
        self.input_file = tk.StringVar()
        self.output_file = tk.StringVar(value="Production_Cost_Report.xlsx")
        self.num_boards = tk.StringVar(value="10")
        self.max_distributors = tk.StringVar(value="0") # 0 = Unlimited
        
        self.exact_match_var = tk.BooleanVar(value=False)
        self.partial_orders_var = tk.BooleanVar(value=True)
        self.optimize_passives_var = tk.BooleanVar(value=True)
        self.consider_fees_var = tk.BooleanVar(value=True) # NEW TOGGLE
        
        self.fee_vars = {
            "US": tk.DoubleVar(value=8.00),
            "EU": tk.DoubleVar(value=20.00),
            "CN": tk.DoubleVar(value=25.00),
            "GLOBAL": tk.DoubleVar(value=15.00)
        }
        
        self.vars = {key: tk.BooleanVar(value=True) for key in DISTRIBUTOR_DB.keys()}

        self.build_ui()

    def build_ui(self):
        top_frame = tk.Frame(self.root)
        top_frame.pack(fill="x", padx=10, pady=10)

        tk.Label(top_frame, text="Input BOM:").grid(row=0, column=0, sticky="w", pady=5)
        tk.Entry(top_frame, textvariable=self.input_file, width=60).grid(row=0, column=1, padx=5, columnspan=2)
        tk.Button(top_frame, text="Browse", command=self.browse_input).grid(row=0, column=3)
        # RESTORED HELP BUTTON
        tk.Button(top_frame, text="?", command=self.show_help, bg="#FFC107", font=("Arial", 9, "bold")).grid(row=0, column=4, padx=5)

        tk.Label(top_frame, text="Output Name:").grid(row=1, column=0, sticky="w", pady=5)
        tk.Entry(top_frame, textvariable=self.output_file, width=60).grid(row=1, column=1, padx=5, columnspan=2)
        tk.Button(top_frame, text="Browse", command=self.browse_output).grid(row=1, column=3)

        tk.Label(top_frame, text="Num Boards:").grid(row=2, column=0, sticky="w", pady=5)
        tk.Entry(top_frame, textvariable=self.num_boards, width=15).grid(row=2, column=1, sticky="w", padx=5)

        tk.Label(top_frame, text="Max Distributors (0 = No Limit):").grid(row=3, column=0, sticky="w", pady=5)
        tk.Entry(top_frame, textvariable=self.max_distributors, width=15).grid(row=3, column=1, sticky="w", padx=5)
        
        tk.Checkbutton(top_frame, text="Require Exact Match (Case-Sensitive)", variable=self.exact_match_var).grid(row=4, column=1, sticky="w", padx=5)
        tk.Checkbutton(top_frame, text="Allow Partial Orders (Multiple Suppliers)", variable=self.partial_orders_var).grid(row=5, column=1, sticky="w", padx=5)
        tk.Checkbutton(top_frame, text="Optimize Passives (Buy extra to meet MOQs)", variable=self.optimize_passives_var).grid(row=6, column=1, sticky="w", padx=5)
        
        # Toggle Box
        tk.Checkbutton(top_frame, text="Consider Regional Delivery Fees in Routing", variable=self.consider_fees_var, fg="blue").grid(row=7, column=1, sticky="w", padx=5)

        # Shipping Fees UI
        fee_frame = tk.LabelFrame(self.root, text="Regional Delivery Fees (Influences optimal routing)")
        fee_frame.pack(fill="x", padx=10, pady=5)
        
        tk.Label(fee_frame, text="US Fee ($):").grid(row=0, column=0, padx=5, pady=5)
        tk.Entry(fee_frame, textvariable=self.fee_vars["US"], width=8).grid(row=0, column=1, padx=5)
        
        tk.Label(fee_frame, text="EU Fee ($):").grid(row=0, column=2, padx=5, pady=5)
        tk.Entry(fee_frame, textvariable=self.fee_vars["EU"], width=8).grid(row=0, column=3, padx=5)
        
        tk.Label(fee_frame, text="CN Fee ($):").grid(row=0, column=4, padx=5, pady=5)
        tk.Entry(fee_frame, textvariable=self.fee_vars["CN"], width=8).grid(row=0, column=5, padx=5)

        tk.Label(fee_frame, text="GLOBAL Fee ($):").grid(row=0, column=6, padx=5, pady=5)
        tk.Entry(fee_frame, textvariable=self.fee_vars["GLOBAL"], width=8).grid(row=0, column=7, padx=5)

        # Groups UI
        group_frame = tk.LabelFrame(self.root, text="Quick Selection Groups")
        group_frame.pack(fill="x", padx=10, pady=5)
        
        btn_frame = tk.Frame(group_frame)
        btn_frame.pack(pady=5)
        tk.Button(btn_frame, text="All", width=10, command=lambda: self.set_group("ALL")).pack(side="left", padx=5)
        tk.Button(btn_frame, text="None", width=10, command=lambda: self.set_group("NONE")).pack(side="left", padx=5)
        tk.Button(btn_frame, text="Auth Only", width=12, command=lambda: self.set_group("AUTH")).pack(side="left", padx=5)
        tk.Button(btn_frame, text="US Only", width=10, command=lambda: self.set_group("US")).pack(side="left", padx=5)
        tk.Button(btn_frame, text="EU Only", width=10, command=lambda: self.set_group("EU")).pack(side="left", padx=5)
        tk.Button(btn_frame, text="Disable CN", width=12, command=lambda: self.set_group("NO_CN")).pack(side="left", padx=5)

        # Dist List UI
        scroll_frame = tk.LabelFrame(self.root, text="Individual Distributors")
        scroll_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        canvas = tk.Canvas(scroll_frame)
        scrollbar = ttk.Scrollbar(scroll_frame, orient="vertical", command=canvas.yview)
        self.checkbox_container = ttk.Frame(canvas)

        self.checkbox_container.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.checkbox_container, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        col, row = 0, 0
        for key, data in DISTRIBUTOR_DB.items():
            text = f"{data['name']} ({data['region']})"
            if not data['auth']: text += " [Indep]"
            
            cb = tk.Checkbutton(self.checkbox_container, text=text, variable=self.vars[key])
            cb.grid(row=row, column=col, sticky="w", padx=10, pady=2)
            
            col += 1
            if col > 3:
                col = 0
                row += 1

        self.btn_run = tk.Button(self.root, text="START SCRAPING", font=("Arial", 11, "bold"), bg="#2196F3", fg="white", command=self.start_scraping)
        self.btn_run.pack(pady=10, ipadx=20, ipady=5)

        self.log_area = scrolledtext.ScrolledText(self.root, height=10, state='disabled', bg="#f4f4f4")
        self.log_area.pack(fill="both", padx=10, pady=5)

    # RESTORED HELP FUNCTION
    def show_help(self):
        messagebox.showinfo("Excel Format Instructions", 
                            "The input Excel file should have at least two columns:\n\n"
                            "1. A column named 'Part Number'\n"
                            "2. A column named 'QTY'\n\n"
                            "Optional: If you include a 'Footprint' or 'Package' column, the scraper will use it "
                            "to filter generic component searches (like '10uF' or '4.7K') while safely ignoring it "
                            "for specific manufacturer part numbers.")

    def set_group(self, action):
        for key, var in self.vars.items():
            data = DISTRIBUTOR_DB[key]
            if action == "ALL": var.set(True)
            elif action == "NONE": var.set(False)
            elif action == "AUTH": var.set(data["auth"])
            elif action == "US": var.set(data["region"] == "US")
            elif action == "EU": var.set(data["region"] == "EU")
            elif action == "NO_CN": 
                if data["region"] == "CN": var.set(False)

    def browse_input(self):
        fname = filedialog.askopenfilename(filetypes=[("Excel files", "*.xlsx *.xls")])
        if fname: self.input_file.set(fname)

    def browse_output(self):
        fname = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel files", "*.xlsx")])
        if fname: self.output_file.set(fname)

    def log(self, msg):
        self.log_area.config(state='normal')
        self.log_area.insert(tk.END, msg + "\n")
        self.log_area.see(tk.END)
        self.log_area.config(state='disabled')
        self.root.update_idletasks()

    def start_scraping(self):
        if not self.input_file.get():
            messagebox.showwarning("Warning", "Select an Input BOM.")
            return
        
        allowed = {k: v.get() for k, v in self.vars.items()}
        if not any(allowed.values()):
            messagebox.showwarning("Warning", "Select at least one distributor.")
            return

        try:
            boards = int(self.num_boards.get())
            max_dist = int(self.max_distributors.get())
            fees = {region: var.get() for region, var in self.fee_vars.items()}
            consider_fees = self.consider_fees_var.get()
        except ValueError:
            messagebox.showwarning("Warning", "Numeric inputs must be valid numbers.")
            return

        self.btn_run.config(state="disabled", text="SCRAPING...")
        self.log_area.config(state='normal')
        self.log_area.delete(1.0, tk.END) 
        self.log_area.config(state='disabled')
        
        threading.Thread(target=self.run_scraper, args=(boards, allowed, fees, max_dist, consider_fees), daemon=True).start()

    def run_scraper(self, num_boards, allowed, fees, max_dist, consider_fees):
        
        # If the user toggled off fee consideration, temporarily zero them out for this run
        if not consider_fees:
            self.log("[!] Note: Delivery fees consideration is DISABLED.")
            fees = {k: 0.0 for k in fees.keys()}
            
        in_file = self.input_file.get()
        out_file = self.output_file.get()
        exact_match = self.exact_match_var.get()
        allow_partial = self.partial_orders_var.get()
        auto_optimize_passives = self.optimize_passives_var.get()
        
        self.log(f"Loading {in_file}...")
        df, part_col, qty_col, footprint_col = load_smart_bom(in_file)
        if df is None:
            self.log("Error: Could not locate 'Part Number' and 'QTY' columns.")
            self.root.after(0, self._finish_scraping_error)
            return
            
        missing_parts_list = []
        partial_breakdown_list = [] 
        new_bom_data = []
        used_distributors = {} # Maps 'Supplier Name' -> 'Region'

        for index, row in df.iterrows():
            part_num = str(row[part_col]).strip()
            qty_per_board = row[qty_col]
            target_qty = qty_per_board * num_boards
            
            footprint_val = None
            if footprint_col and pd.notna(row[footprint_col]):
                val = str(row[footprint_col]).strip()
                if val.lower() != 'nan' and val != '': 
                    footprint_val = val
            
            is_generic = is_generic_passive(part_num)
            active_footprint = footprint_val if (is_generic and footprint_val) else None
            optimize_tiers = True if (is_generic and auto_optimize_passives) else False
            
            log_str = f"Searching: {part_num} | Need: {target_qty} pcs..."
            self.log(log_str)
            
            purchases = search_findchips(
                part_number=part_num, 
                target_qty=target_qty, 
                allowed_distributors=allowed, 
                used_distributors=used_distributors,
                shipping_fees=fees,
                max_distributors=max_dist,
                log_callback=self.log,
                exact_match=exact_match,
                allow_partial=allow_partial,
                footprint=active_footprint,
                optimize_tiers=optimize_tiers
            )
            
            if purchases:
                fulfilled_total = sum(p['qty'] for p in purchases)
                true_total_cost = sum(p['price'] * p['qty'] for p in purchases)
                cheapest_p = min(purchases, key=lambda x: x['price'])
                
                new_row = row.to_dict()
                new_row['Total Required QTY'] = target_qty
                new_row['Fulfilled QTY'] = fulfilled_total
                
                if len(purchases) > 1:
                    new_row['Supplier'] = f"Multiple (Primary: {cheapest_p['supplier']})"
                    for p in purchases:
                        partial_breakdown_list.append({
                            part_col: part_num,
                            'Supplier': p['supplier'],
                            'Partial QTY Bought': p['qty'],
                            'Unit Price': p['price'],
                            'Total Cost': p['price'] * p['qty'],
                            'Product Link': p['link']
                        })
                else:
                    new_row['Supplier'] = cheapest_p['supplier']
                
                new_row['Unit Price'] = cheapest_p['price'] 
                new_row['Total Part Cost'] = true_total_cost
                new_row['Cost Per Single Board (For this part)'] = true_total_cost / num_boards
                new_row['Product Link'] = cheapest_p['link']
                new_bom_data.append(new_row)
                
                for p in purchases:
                    self.log(f"  -> BOUGHT: {p['qty']} from {p['supplier']} at ${p['price']:.4f}/ea")
                
                if fulfilled_total < target_qty:
                    missing_parts_list.append(f"{part_num} (Short {target_qty - fulfilled_total} pcs)")
            else:
                new_row = row.to_dict()
                new_row['Total Required QTY'] = target_qty
                new_row['Fulfilled QTY'] = 0
                new_row['Supplier'] = "Not Found / Filtered Out"
                new_row['Unit Price'] = 0.0
                new_row['Total Part Cost'] = 0.0
                new_row['Cost Per Single Board (For this part)'] = 0.0
                new_row['Product Link'] = ""
                new_bom_data.append(new_row)
                
                missing_parts_list.append(part_num)
                self.log("  -> No valid allowed distributor found.")
                
            time.sleep(2.5)

        # Final Calculations
        df_new = pd.DataFrame(new_bom_data)
        cost_for_one_board = df_new['Cost Per Single Board (For this part)'].sum()
        grand_total_production = df_new['Total Part Cost'].sum()
        
        total_logistics = sum(fees.get(region, 0.0) for region in used_distributors.values())
        grand_total_with_shipping = grand_total_production + total_logistics

        summary_data = [
            {col: "" for col in df_new.columns}, 
            {col: "" for col in df_new.columns}, 
            {col: "" for col in df_new.columns},
            {col: "" for col in df_new.columns}
        ]
        
        summary_data[1][part_col] = "SUM PER BOARD (Parts Only):"
        summary_data[1]['Cost Per Single Board (For this part)'] = cost_for_one_board
        
        summary_data[2][part_col] = f"TOTAL SUM ({num_boards} Boards - Parts Only):"
        summary_data[2]['Total Part Cost'] = grand_total_production
        
        summary_data[3][part_col] = f"GRAND TOTAL (Includes ${total_logistics:.2f} Logistics):"
        summary_data[3]['Total Part Cost'] = grand_total_with_shipping

        # Append Partials and Missing
        if partial_breakdown_list:
            summary_data.append({col: "" for col in df_new.columns})
            header_row = {col: "" for col in df_new.columns}
            header_row[part_col] = "--- PARTIAL FULFILLMENT BREAKDOWN ---"
            summary_data.append(header_row)
            for partial in partial_breakdown_list:
                p_row = {col: "" for col in df_new.columns}
                p_row[part_col] = partial[part_col]
                p_row['Supplier'] = partial['Supplier']
                p_row['Fulfilled QTY'] = partial['Partial QTY Bought']
                p_row['Unit Price'] = partial['Unit Price']
                p_row['Total Part Cost'] = partial['Total Cost']
                p_row['Product Link'] = partial['Product Link']
                summary_data.append(p_row)

        if missing_parts_list:
            summary_data.append({col: "" for col in df_new.columns})
            header_row = {col: "" for col in df_new.columns}
            header_row[part_col] = "--- MISSING / SHORT PARTS LIST ---"
            summary_data.append(header_row)
            for missing_part in missing_parts_list:
                part_row = {col: "" for col in df_new.columns}
                part_row[part_col] = missing_part
                part_row['Supplier'] = "FAILED TO FULLY LOG SUPPLIER"
                summary_data.append(part_row)

        df_summary = pd.DataFrame(summary_data)
        df_final = pd.concat([df_new, df_summary], ignore_index=True)

        self.log("\n--- Complete ---")
        self.log(f"Suppliers Used: {len(used_distributors)} ({', '.join(used_distributors.keys())})")
        self.log(f"Total Logistics Penalties: ${total_logistics:.2f}")
        self.log(f"Total Production Sum (Parts Only): ${grand_total_production:.2f}")
        self.log(f"Grand Total (Parts + Shipping): ${grand_total_with_shipping:.2f}")
        
        df_final.to_excel(out_file, index=False)
        self.log(f"Report saved to: {out_file}")
        self.root.after(0, self._finish_scraping, out_file)
            
    def _finish_scraping(self, out_file):
        self.btn_run.config(state="normal", text="START SCRAPING")
        messagebox.showinfo("Success", f"Scraping complete! Data saved to {out_file}")
        
    def _finish_scraping_error(self):
        self.btn_run.config(state="normal", text="START SCRAPING")

if __name__ == "__main__":
    root = tk.Tk()
    app = BOMScraperApp(root)
    root.mainloop()