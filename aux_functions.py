import requests
import json
from selenium_browser import CommissionFormBrowser

_BROWSER = None

def _ensure_browser():
    global _BROWSER
    # (Re)create if missing or closed
    if _BROWSER is None or getattr(_BROWSER, "driver", None) is None:
        _BROWSER = CommissionFormBrowser()  # will raise later if chromedriver missing
    return _BROWSER

def close_browser():
    global _BROWSER
    if _BROWSER:
        try:
            _BROWSER.close()
        finally:
            _BROWSER = None

##### Support functions #####
def call_gcp_function(url:str, payload:dict) -> dict:
    """Executes the specified GCP cloud function and passes the given elements.
    Args:
        url (str): The url of the cloud function
        payload (dict): The elements to pass to the cloud function
    Returns:
        dict: A dictionary with the response of the cloud function"""
    
    ans = requests.post(url,
                        json=payload)
    return json.loads(ans.text)

def get_missing_forms():
    """Connects to Google Drive Sheets to retrieve the pending commission forms
    Args:
        None
    Returns:
        None"""
    
    url = "gcp-cloud-run-google-sheets-function-url"
    payload = {"action": "retrieve"}

    return call_gcp_function(url, payload)["data"]

def save_form_ids(commission_forms:list) -> list:
    """Connects to Google Drive Sheets to save the created commission form IDs
    Args:
        commission_forms (list): The list with all the commission forms that need their ID
    Returns:
        list: A list with the status indicating if each form was uploaded succesfully or not"""
    

    url = "gcp-cloud-run-google-sheets-function-url"
    
    statuses = []

    for form in commission_forms:
        payload = {"action": "write",
                    "data": form}

        statuses.append(call_gcp_function(url, payload)["status"])
    
    return statuses

def get_form_id(commission_form:dict) -> dict:
    """Browses the web to generate the form ID of each sales form and updates the commission forms
    Args:
        commission_form (dict): The dictionary with all the commission data that need their ID
    Returns:
        list: The new list with updated commission forms with their IDs"""
    
    print("Uploading the data and getting the form ID")
    browser = _ensure_browser()    
    new_form = browser.create_commission_form(commission_form)
    print("\t> Done!\n")
    return new_form

def get_commission_forms_data() -> list:
    """Uses Gemini to evaluate and organize the data into their corresponding commission forms.
    Args:
        None
    Returns:
        list: A list with all the information of each commission form that needs to be created"""
    
    print("Retrieving the missing rows from Google Sheets")
    missing_clients = get_missing_forms()
    print("\t> Done!\n")

    print("Organizing the data into commission forms")
    url = "gcp-cloud-run-gcp-gemini-function-url"
    payload = {"data": missing_clients}
    print("\t> Done!\n")

    return call_gcp_function(url, payload)