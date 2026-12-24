from pathlib import Path


if __name__ == "__main__":
    print(
        "Volvo's migration to OAuth 2.0, Keycloak and Volvo ID 2.0 means that\n"
        "the previous authentication method is no longer available.\n\n"
        "To get your Volvo Recharge plugin up and running, follow these steps:\n\n"
        "1. Create a new token.ini file using the authorization page:\n"
        "https://akamming.github.io/Domoticz_VolvoRecharge_Plugin/authorize.html\n\n"
        "2. Stop Domoticz.\n\n"
        "3. Save the token.ini file from step 1 in this directory: "
        f"{Path(__file__).resolve().parent}\n"
        "   If a token.ini file already exists there, you can overwrite it.\n\n"
        "4. Start Domoticz again.\n\n"
        "5. If you haven't already, add the Volvo Recharge plugin in Domoticz.\n\n"
        "6. Check that the plugin connects to Volvo and works as expected.\n"
        "   For detailed troubleshooting, set Debug to All in the plugin\n"
        "   settings on the Domoticz Hardware page.\n"
    )
