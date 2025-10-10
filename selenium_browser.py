from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    StaleElementReferenceException,
    TimeoutException,
    WebDriverException
)
from selenium.webdriver.chrome.service import Service as ChromeService  # <-- correct import

from config import Config


class CommissionFormBrowser:
    """
    Browser automation to create and update commission forms.
    Now supports running multiple forms in the same browser session safely:
      - _ensure_logged_in() avoids re-logging when already authenticated
      - No auto-quit between forms; call .close() when you’re done
    """

    def __init__(self):
        self.driver = self._setup_driver()

    def _setup_driver(self) -> webdriver.Chrome:
        print("[SYSTEM] Setting up the driver...")
        chrome_options = Options()
        chrome_options.add_argument("--headless=new")
        chrome_options.add_argument("--window-size=1920,1080")
        chrome_options.add_argument("--disable-background-networking")
        chrome_options.add_argument("--disable-notifications")
        chrome_options.add_argument(
            "--disable-features=PushMessaging,NotificationTriggers,OnDeviceSpeechRecognition,LiveCaption"
        )
        chrome_options.add_experimental_option("excludeSwitches", ["enable-logging"])

        # 1) Missing chromedriver → hard fail
        if not Config.SELENIUM_DRIVER_PATH:
            raise FileNotFoundError(
                "No se encontró 'chromedriver' junto al ejecutable.\n\n"
                "Coloca 'chromedriver.exe' (Windows) o 'chromedriver' (macOS/Linux) "
                "en la misma carpeta donde está la aplicación y vuelve a intentarlo."
            )

        try:
            print(f"\t> Using chromedriver: {Config.SELENIUM_DRIVER_PATH}")
            service = ChromeService(executable_path=Config.SELENIUM_DRIVER_PATH)
            driver = webdriver.Chrome(service=service, options=chrome_options)
        except WebDriverException as e:
            # 2) Driver initialization failed → hard fail
            raise RuntimeError(f"No fue posible iniciar el navegador (Selenium): {e.msg}") from e
        except Exception as e:
            raise RuntimeError(f"No fue posible iniciar el navegador (Selenium): {e}") from e

        # Navigate to start URL (keep your _secret_or_env logic)
        url = Config.SELENIUM_DRIVER_URL
        print(f"\t> Navigating to: {url}")
        driver.get(url)
        print("\t> Driver ready!")
        return driver

    def _teardown(self):
        """Close the Selenium webdriver."""
        if getattr(self, "driver", None):
            print("[SYSTEM] Tearing down the driver...")
            try:
                self.driver.quit()
            finally:
                self.driver = None

    # Public close() you can call from outside
    def close(self):
        self._teardown()

    # ------------------------- Small Helpers -------------------------
    def _safe_click(self, target, timeout=10):
        """
        Click a locator tuple or WebElement safely:
        - waits for clickability
        - scrolls into view
        - falls back to JS click if intercepted
        """
        wait = WebDriverWait(self.driver, timeout)

        if isinstance(target, tuple):
            el = wait.until(EC.element_to_be_clickable(target))
        else:
            el = target
            wait.until(lambda d: el.is_displayed() and el.is_enabled())

        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
        try:
            el.click()
        except (ElementClickInterceptedException, StaleElementReferenceException):
            self.driver.execute_script("arguments[0].click();", el)

    def _element_present(self, locator, timeout=3) -> bool:
        try:
            WebDriverWait(self.driver, timeout).until(EC.presence_of_element_located(locator))
            return True
        except TimeoutException:
            return False

    # ------------------------- Session Guards -------------------------
    def _is_logged_in(self, timeout: int = 3) -> bool:
        """Heuristic: a post-login element that’s stable across pages."""
        return self._element_present((By.CSS_SELECTOR, "button[aria-label='Commissions Dropdown']"), timeout)

    def _go_home(self):
        """Navigate to the base URL (useful if session is on an unknown page)."""
        try:
            base = Config.SELENIUM_DRIVER_URL
        except Exception:
            base = "https://www.evotravelagent.com/dash/user_guide"
        if not self.driver.current_url.startswith("https://www.evotravelagent.com/"):
            self.driver.get(base)

    def _go_to_commissions_hub(self):
        """
        Ensure we are on the Commissions Hub page that shows the 'New Commission' button.
        Works whether already logged in or not; caller should have ensured login.
        """
        wait = WebDriverWait(self.driver, 15)
        new_comm_btn = (By.CSS_SELECTOR, "div.dt-buttons > button.btn.btn-primary")

        # Already there?
        if self._element_present(new_comm_btn, timeout=2):
            return

        # Otherwise open the menu and click "Commissions Hub"
        dropdown = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "button[aria-label='Commissions Dropdown']")))
        self._safe_click(dropdown)

        commissions_hub = wait.until(EC.element_to_be_clickable((By.XPATH, "//a[contains(text(),'Commissions Hub')]")))
        self._safe_click(commissions_hub)

        # Wait until the "New Commission" button is present
        wait.until(EC.element_to_be_clickable(new_comm_btn))

    def _ensure_logged_in(self):
        """Log in only if necessary; otherwise no-op."""
        if not self._is_logged_in():
            result = self._login()
            if "Error" in result:
                raise RuntimeError(result)

    # ------------------------- Flows -------------------------
    def _login(self) -> str:
        print("[SYSTEM] Logging in...")
        wait = WebDriverWait(self.driver, 15)
        username = Config.SELENIUM_USERNAME
        password = Config.SELENIUM_PASSWORD
        if not username or not password:
            return "Error during login: missing credentials (set Secret Manager or EVTA_USERNAME/EVTA_PASSWORD)"

        try:
            print("\t> Clicking on login button...")
            login_button = wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "button[aria-label='Login to your travel site']"))
            )
            self._safe_click(login_button)

            # Insert the username
            print("\t> Inserting username...")
            wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "#loginModal.show")))
            agent_box = wait.until(EC.element_to_be_clickable((By.ID, "email-login-modal")))
            self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", agent_box)
            ActionChains(self.driver).move_to_element(agent_box).click().perform()
            agent_box.send_keys(username)

            # Insert the password
            print("\t> Inserting password...")
            password_box = self.driver.find_element(By.ID, "password-login-modal")
            password_box.send_keys(password)

            # Submit
            print("\t> Login button...")
            submit_button = wait.until(EC.element_to_be_clickable((By.ID, "login-submit-modal")))
            self._safe_click(submit_button)

            # Navigate to Commissions Hub
            print("\t> Clicking Commissions Dropdown...")
            dropdown_btn = wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "button[aria-label='Commissions Dropdown']"))
            )
            self._safe_click(dropdown_btn)

            print("\t> Going to Commissions Hub...")
            commissions_hub = wait.until(
                EC.element_to_be_clickable((By.XPATH, "//a[contains(text(),'Commissions Hub')]"))
            )
            self._safe_click(commissions_hub)

            return "Login successful"
        except Exception as e:
            return f"Error during login: {e}"

    def _new_commission_form(self, nickname: str) -> str:
        """Click 'New Commission', set the name, accept disclaimer, submit."""
        print(f"[SYSTEM] Creating a new commission form: {nickname}...")
        try:
            wait = WebDriverWait(self.driver, 15)
            # New Commission button on the hub
            new_commission_button = wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "div.dt-buttons > button.btn.btn-primary"))
            )
            self._safe_click(new_commission_button)

            # Name
            print("\t> Adding package name...")
            form_name = self.driver.find_element(By.ID, "travelPackageNameInput")
            form_name.send_keys(nickname)

            # Accept terms
            print("\t> Accepting terms and conditions...")
            terms_checkbox = wait.until(EC.element_to_be_clickable((By.ID, "acceptDisclaimer")))
            self._safe_click(terms_checkbox)

            # Submit
            submit_button = wait.until(EC.element_to_be_clickable((By.ID, "createButton")))
            self._safe_click(submit_button)

            return "New commission form created successfully"
        except Exception as e:
            return f"Error creating new commission form: {e}"

    def _new_client(self, traveler_data: dict) -> str:
        """Create a new traveler/client on the current commission form."""
        print("[SYSTEM] Creating a new traveler...")
        try:
            wait = WebDriverWait(self.driver, 15)
            new_traveler_button = wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "button[title='Create a new traveler (Shortcut: n)']"))
            )
            self._safe_click(new_traveler_button)

            first_name = self.driver.find_element(By.ID, "firstNameInput")
            last_name = self.driver.find_element(By.ID, "TravelerForm_LastName")
            email = self.driver.find_element(By.ID, "travelerEmailInput")
            phone = self.driver.find_element(By.ID, "travelerPhoneInput")

            first_name.send_keys(traveler_data["first_name"])
            last_name.send_keys(traveler_data["last_name"])
            email.send_keys(traveler_data["email"])
            phone.send_keys(traveler_data["phone"])

            create_button = wait.until(EC.element_to_be_clickable((By.ID, "saveButton")))
            self._safe_click(create_button)
            return "New traveler created successfully"
        except Exception as e:
            return f"Error creating new traveler: {e}"

    def _add_supplier(self, supplier_text: str) -> bool:
        """Autocomplete supplier selection and verify hidden SupplierId is populated."""
        wait = WebDriverWait(self.driver, 10)
        try:
            supplier = wait.until(EC.element_to_be_clickable((By.ID, "SupplierName")))
            self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", supplier)

            supplier.click()
            supplier.send_keys(Keys.CONTROL, "a")
            supplier.send_keys(Keys.DELETE)

            supplier.send_keys(supplier_text)
            self.driver.execute_script(
                "arguments[0].dispatchEvent(new Event('input', {bubbles:true}));", supplier
            )
            supplier.send_keys(Keys.ARROW_DOWN)

            try:
                # find a visible item wrapper then walk up to UL
                menu = wait.until(
                    EC.visibility_of_element_located(
                        (By.CSS_SELECTOR, "ul.ui-autocomplete li.ui-menu-item div.ui-menu-item-wrapper")
                    )
                ).find_element(By.XPATH, "./ancestor::ul")
            except TimeoutException:
                supplier.send_keys(Keys.ENTER)
            else:
                try:
                    exact = menu.find_element(
                        By.XPATH,
                        f".//div[contains(@class,'ui-menu-item-wrapper')][normalize-space()=\"{supplier_text}\"]",
                    )
                    self.driver.execute_script("arguments[0].scrollIntoView({block:'nearest'});", exact)
                    exact.click()
                except Exception:
                    first = menu.find_element(By.XPATH, ".//li[contains(@class,'ui-menu-item')][1]/div")
                    self.driver.execute_script("arguments[0].scrollIntoView({block:'nearest'});", first)
                    first.click()

            self.driver.execute_script("arguments[0].blur();", supplier)

            try:
                wait.until(
                    lambda d: d.find_element(By.ID, "SupplierId").get_attribute("value")
                    not in ("", "00000000-0000-0000-0000-000000000000")
                )
            except TimeoutException:
                sid = self.driver.find_element(By.ID, "SupplierId").get_attribute("value")
                if sid in ("", "00000000-0000-0000-0000-000000000000"):
                    return False

            return True
        except Exception as e:
            print(f"[WARN] add_supplier had a recoverable error: {e}")
            try:
                sid = self.driver.find_element(By.ID, "SupplierId").get_attribute("value")
                return sid not in ("", "00000000-0000-0000-0000-000000000000")
            except Exception:
                return False

    def _save_component(self):
        """Click the component save/submit button inside the form, robustly."""
        wait = WebDriverWait(self.driver, 15)
        try:
            self.driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
            wait.until(
                lambda d: not any(
                    el.is_displayed()
                    for el in d.find_elements(
                        By.CSS_SELECTOR,
                        "ul.ui-menu[role='listbox'], ul.ui-autocomplete, .ui-widget.ui-widget-content.ui-autocomplete",
                    )
                )
            )
        except TimeoutException:
            pass

        create_btn_locator = (By.CSS_SELECTOR, "form#mainForm button.btn.btn-primary[type='submit']")
        attempts = 0
        while attempts < 3:
            attempts += 1
            try:
                create_button = wait.until(EC.element_to_be_clickable(create_btn_locator))
                self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", create_button)
                try:
                    self._safe_click(create_button)
                except ElementClickInterceptedException:
                    self.driver.execute_script("arguments[0].click();", create_button)
                break
            except StaleElementReferenceException:
                continue

    # ------------------------- Component Builders -------------------------
    def _new_activity(self, component_data: dict) -> str:
        print("\t> Creating a new activity...")
        try:
            wait = WebDriverWait(self.driver, 15)
            actividad_option = wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "a.dropdown-item[href*='/components/activity']"))
            )
            self._safe_click(actividad_option)

            self.driver.find_element(By.ID, "BookingDate").send_keys(component_data["booking_date"])
            self._add_supplier(component_data["supplier"])
            self.driver.find_element(By.ID, "StartDate").send_keys(component_data["start_date"])
            self.driver.find_element(By.ID, "EndDate").send_keys(component_data["end_date"])

            itinerary_details = self.driver.find_element(By.ID, "ActivityName")
            itinerary_details.clear()
            itinerary_details.send_keys(component_data["itinerary_details"])

            select_currency = Select(self.driver.find_element(By.ID, "CurrencyId"))
            select_currency.select_by_visible_text("US Dollar")

            commission_amount = self.driver.find_element(By.ID, "TravelComponentInput_EstimatedCommission")
            commission_amount.clear()
            commission_amount.send_keys(component_data["commission_amount"])

            total_sales_amount = self.driver.find_element(By.ID, "TotalSalesAmount")
            total_sales_amount.clear()
            total_sales_amount.send_keys(component_data["total_sales_amount"])

            self.driver.find_element(By.ID, "SupplierReferenceId").send_keys(component_data["booking_reference"])

            self._save_component()
            return "New activity created successfully"
        except Exception as e:
            return f"Error creating new activity: {e}"

    def _new_car(self, component_data: dict) -> str:
        print("\t> Creating a new car rental...")
        try:
            wait = WebDriverWait(self.driver, 15)
            car_option = wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "a.dropdown-item[href*='/components/car']"))
            )
            self._safe_click(car_option)

            self.driver.find_element(By.ID, "BookingDate").send_keys(component_data["booking_date"])
            self._add_supplier(component_data["supplier"])
            self.driver.find_element(By.ID, "StartDate").send_keys(component_data["start_date"])
            self.driver.find_element(By.ID, "EndDate").send_keys(component_data["end_date"])
            self.driver.find_element(By.ID, "CarRentalCompany").send_keys(component_data["car_rental_company"])

            select_currency = Select(self.driver.find_element(By.ID, "CurrencyId"))
            select_currency.select_by_visible_text("US Dollar")

            commission_amount = self.driver.find_element(By.ID, "TravelComponentInput_EstimatedCommission")
            commission_amount.clear()
            commission_amount.send_keys(component_data["commission_amount"])

            total_sales_amount = self.driver.find_element(By.ID, "TotalSalesAmount")
            total_sales_amount.clear()
            total_sales_amount.send_keys(component_data["total_sales_amount"])

            self.driver.find_element(By.ID, "SupplierReferenceId").send_keys(component_data["booking_reference"])

            self._save_component()
            return "New car rental created successfully"
        except Exception as e:
            return f"Error creating new car rental: {e}"

    def _new_cruise(self, component_data: dict) -> str:
        print("\t> Creating a new cruise...")
        try:
            wait = WebDriverWait(self.driver, 15)
            cruise_option = wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "a.dropdown-item[href*='/components/cruise']"))
            )
            self._safe_click(cruise_option)

            self.driver.find_element(By.ID, "BookingDate").send_keys(component_data["booking_date"])
            self._add_supplier(component_data["supplier"])
            self.driver.find_element(By.ID, "StartDate").send_keys(component_data["start_date"])
            self.driver.find_element(By.ID, "EndDate").send_keys(component_data["end_date"])
            self.driver.find_element(By.ID, "CruiseCompany").send_keys(component_data["cruise_company"])
            self.driver.find_element(By.ID, "VesselName").send_keys(component_data["ship_name"])

            select_currency = Select(self.driver.find_element(By.ID, "CurrencyId"))
            select_currency.select_by_visible_text("US Dollar")

            commission_amount = self.driver.find_element(By.ID, "TravelComponentInput_EstimatedCommission")
            commission_amount.clear()
            commission_amount.send_keys(component_data["commission_amount"])

            total_sales_amount = self.driver.find_element(By.ID, "TotalSalesAmount")
            total_sales_amount.clear()
            total_sales_amount.send_keys(component_data["total_sales_amount"])

            self.driver.find_element(By.ID, "SupplierReferenceId").send_keys(component_data["booking_reference"])

            self._save_component()
            return "New cruise created successfully"
        except Exception as e:
            return f"Error creating new cruise: {e}"

    def _new_hotel(self, component_data: dict) -> str:
        print("\t> Creating a new hotel...")
        try:
            wait = WebDriverWait(self.driver, 15)
            hotel_option = wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "a.dropdown-item[href*='/components/hotel']"))
            )
            self._safe_click(hotel_option)

            self.driver.find_element(By.ID, "BookingDate").send_keys(component_data["booking_date"])
            self._add_supplier(component_data["supplier"])
            self.driver.find_element(By.ID, "StartDate").send_keys(component_data["start_date"])
            self.driver.find_element(By.ID, "EndDate").send_keys(component_data["end_date"])
            self.driver.find_element(By.ID, "HotelName").send_keys(component_data["hotel_name"])

            select_currency = Select(self.driver.find_element(By.ID, "CurrencyId"))
            select_currency.select_by_visible_text("US Dollar")

            commission_amount = self.driver.find_element(By.ID, "TravelComponentInput_EstimatedCommission")
            commission_amount.clear()
            commission_amount.send_keys(component_data["commission_amount"])

            total_sales_amount = self.driver.find_element(By.ID, "TotalSalesAmount")
            total_sales_amount.clear()
            total_sales_amount.send_keys(component_data["total_sales_amount"])

            self.driver.find_element(By.ID, "SupplierReferenceId").send_keys(component_data["booking_reference"])

            self._save_component()
            return "New hotel created successfully"
        except Exception as e:
            return f"Error creating new hotel: {e}"

    def _new_package(self, component_data: dict) -> str:
        print("\t> Creating a new package...")
        try:
            wait = WebDriverWait(self.driver, 15)
            package_option = wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "a.dropdown-item[href*='/components/package']"))
            )
            self._safe_click(package_option)

            self.driver.find_element(By.ID, "BookingDate").send_keys(component_data["booking_date"])
            self._add_supplier(component_data["supplier"])
            self.driver.find_element(By.ID, "StartDate").send_keys(component_data["start_date"])
            self.driver.find_element(By.ID, "EndDate").send_keys(component_data["end_date"])

            # Package components
            activity_button = wait.until(EC.element_to_be_clickable((By.ID, "choice_790540000")))
            self._safe_click(activity_button)
            hotel_button = wait.until(EC.element_to_be_clickable((By.ID, "choice_790540005")))
            self._safe_click(hotel_button)

            itinerary_details = self.driver.find_element(By.ID, "ActivityName")
            itinerary_details.send_keys(component_data["itinerary_details"])

            select_currency = Select(self.driver.find_element(By.ID, "CurrencyId"))
            select_currency.select_by_visible_text("US Dollar")

            commission_amount = self.driver.find_element(By.ID, "TravelComponentInput_EstimatedCommission")
            commission_amount.clear()
            commission_amount.send_keys(component_data["commission_amount"])

            total_sales_amount = self.driver.find_element(By.ID, "TotalSalesAmount")
            total_sales_amount.clear()
            total_sales_amount.send_keys(component_data["total_sales_amount"])

            self.driver.find_element(By.ID, "SupplierReferenceId").send_keys(component_data["booking_reference"])

            self._save_component()
            return "New package created successfully"
        except Exception as e:
            return f"Error creating new package: {e}"

    def _new_component(self, component_data: dict) -> str:
        """Open the 'new component' menu and route to the proper builder."""
        print("[SYSTEM] Creating a new component...")
        wait = WebDriverWait(self.driver, 15)

        try:
            new_component_button = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "button[id='dropdownMenuButton']")))
            self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", new_component_button)
            self._safe_click(new_component_button)
        except Exception as e:
            return f"Error clicking new component button: {e}"

        t = component_data["type"]
        if t == "Actividad":
            return self._new_activity(component_data)
        if t == "Car":
            return self._new_car(component_data)
        if t == "Cruise":
            return self._new_cruise(component_data)
        if t == "Hotel":
            return self._new_hotel(component_data)
        if t == "Package":
            return self._new_package(component_data)
        return f"Unknown component type: {t}"

    def _confirm_commission_form(self) -> str:
        """Confirm and capture the commission form ID."""
        print("[SYSTEM] Confirming the commission form...")
        try:
            wait = WebDriverWait(self.driver, 15)
            commission_id_element = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "span.user-select-all")))
            commission_id = commission_id_element.text

            confirm_button = wait.until(EC.element_to_be_clickable((By.ID, "btnSubmit")))
            self._safe_click(confirm_button)

            return commission_id
        except Exception as e:
            return f"Error confirming commission form: {e}"

    # ------------------------- Public APIs -------------------------
    def create_commission_form(self, commission_form: dict) -> dict:
        """
        Create a new commission form and return the updated dict with 'form_id'.
        DOES NOT quit the driver. Call .close() when all work is finished.
        """
        # Make sure we’re logged in and on the hub
        self._go_home()                 # optional, keeps session anchored
        self._ensure_logged_in()        # idempotent
        self._go_to_commissions_hub()   # ensure presence of "New Commission" button

        print("Creating new commission form...")
        new_commission_result = self._new_commission_form(commission_form["form_name"])
        if "Error" in new_commission_result:
            return new_commission_result
        print("\t> Done!\n")

        print("Adding client details...")
        new_client_result = self._new_client(commission_form["client_data"])
        if "Error" in new_client_result:
            return new_client_result
        print("\t> Done!\n")

        for component in commission_form["components"]:
            print(f"Adding component: {component['type']}")
            new_component_result = self._new_component(component)
            if "Error" in new_component_result:
                return new_component_result
            print("\t> Done!\n")

        print("Getting commission form ID")
        confirm_result = self._confirm_commission_form()
        if "Error" in confirm_result:
            return confirm_result
        else:
            commission_form["form_id"] = confirm_result
        print("\t> Done!\n")

        print("Commission form created successfully")
        return commission_form

    def test_commission_form(self, commission_forms: list, commission_id: str) -> list:
        """
        Fill components into an existing (e.g., cancelled) form identified by commission_id.
        DOES NOT quit the driver; call .close() after batch is done.
        """
        print("[SYSTEM] Testing in existing form...")
        wait = WebDriverWait(self.driver, 15)

        # Ensure session and hub visibility; then locate the row
        self._go_home()
        self._ensure_logged_in()
        self._go_to_commissions_hub()

        print("\t> Going to existing form...")
        row = wait.until(
            EC.element_to_be_clickable(
                (By.XPATH, f"//table[@id='agentInvoiceTable']//tr[td[normalize-space()='{commission_id}']]")
            )
        )
        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", row)
        self._safe_click(row)

        for form in commission_forms:
            for component in form["components"]:
                print(f"\t> Adding component: {component['type']}")
                new_component_result = self._new_component(component)
                if "Error" in new_component_result:
                    return new_component_result

            print("\t> Getting commission form ID")
            confirm_result = self._confirm_commission_form()
            if "Error" in confirm_result:
                return confirm_result
            else:
                form["form_id"] = confirm_result

        print("All commission forms created successfully")
        return commission_forms
    
if __name__ == "__main__":
    browser = CommissionFormBrowser()

    commission_form_data_1 = {
        "form_name": "Juancarlos Bodoque - Disney World",
        "form_id": "",
        "client_data": {"first_name": "Juancarlos",
                        "last_name": "Bodoque",
                        "email": "corre@prueba.com",
                        "phone": "123456"},
        "components": [
            {
                "type": "Package",
                "booking_date": "29/08/2025",
                "supplier": "WALT DISNEY TRAVEL CO INC",
                "start_date": "16/01/2026",
                "end_date": "19/01/2026",
                "itinerary_details": "Disney's Art of Animation Resort",
                "commission_amount": "78.20",
                "total_sales_amount": "123.45",
                "booking_reference": "abcdefg"
            }
        ]
    }

    commission_form_data_2 = {
        "form_name": "Tulio Trevino - Orlando",
        "form_id": "",
        "client_data": {"first_name": "Tulio",
                        "last_name": "Trevino",
                        "email": "corre@prueba.com",
                        "phone": "456123"},
        "components": [
            {
                "type": "Package",
                "booking_date": "29/08/2025",
                "supplier": "WALT DISNEY TRAVEL CO INC",
                "start_date": "16/01/2026",
                "end_date": "19/01/2026",
                "itinerary_details": "Disney's Art of Animation Resort",
                "commission_amount": "78.20",
                "total_sales_amount": "123.45",
                "booking_reference": "abcdefg"
            },
            {
                "type": "Package",
                "booking_date": "29/08/2025",
                "supplier": "Universal Parks & Resorts",
                "start_date": "16/01/2026",
                "end_date": "19/01/2026",
                "itinerary_details": "Universal Cabana Bay Beach Resort",
                "commission_amount": "227.22",
                "total_sales_amount": "1636.39",
                "booking_reference": "rteysd"
            }
        ]
    }
    
    # ans = browser.test_commission_form([commission_form_data_1, commission_form_data_2], "EVO2025046626")

    for form in [commission_form_data_1, commission_form_data_2]:
        browser.create_commission_form(form)