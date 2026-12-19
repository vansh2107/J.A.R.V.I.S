"""Google People API integration for JARVIS: list, search, add, update, delete.

Ported from the Automation Hub's ``auto/contacts/contacts_client.py``.
"""

from __future__ import annotations

from typing import Optional

from googleapiclient.errors import HttpError

from .auth import get_service

PERSON_FIELDS = "names,emailAddresses,phoneNumbers,organizations,addresses"


def _people():
    return get_service("contacts", "people", "v1")


def _fmt(person: dict) -> dict:
    names = person.get("names", [{}])
    name = names[0].get("displayName", "") if names else ""
    emails = [e.get("value", "") for e in person.get("emailAddresses", [])]
    phones = [p.get("value", "") for p in person.get("phoneNumbers", [])]
    orgs = [o.get("name", "") for o in person.get("organizations", [])]
    return {
        "resource_name": person.get("resourceName", ""),
        "name": name,
        "emails": emails,
        "phones": phones,
        "organizations": orgs,
    }


def list_contacts(page_size: int = 100) -> list:
    """List contacts (newest first, as returned by the API)."""
    service = _people()
    resp = (
        service.connections()
        .list(resourceName="people/me", pageSize=min(page_size, 1000), personFields=PERSON_FIELDS)
        .execute()
    )
    return [_fmt(p) for p in resp.get("connections", [])]


def search_contacts(query: str, page_size: int = 10) -> list:
    """Search contacts by name, email, phone, or organization."""
    service = _people()
    resp = (
        service.searchContacts(query=query, pageSize=min(page_size, 30), readMask=PERSON_FIELDS)
        .execute()
    )
    results = []
    for item in resp.get("results", []):
        person = item.get("person", {})
        if person:
            results.append(_fmt(person))
    return results


def create_contact(
    given_name: str,
    family_name: str = "",
    email: Optional[str] = None,
    phone: Optional[str] = None,
    organization: Optional[str] = None,
) -> dict:
    service = _people()
    body: dict = {"names": [{"givenName": given_name, "familyName": family_name}]}
    if email:
        body["emailAddresses"] = [{"value": email}]
    if phone:
        body["phoneNumbers"] = [{"value": phone}]
    if organization:
        body["organizations"] = [{"name": organization}]
    person = service.createContact(body=body).execute()
    return _fmt(person)


def update_contact(
    resource_name: str,
    given_name: Optional[str] = None,
    family_name: Optional[str] = None,
    email: Optional[str] = None,
    phone: Optional[str] = None,
    organization: Optional[str] = None,
) -> dict:
    """Update a contact; only the fields you pass are changed."""
    service = _people()
    person = service.get(resourceName=resource_name, personFields=PERSON_FIELDS).execute()
    update_fields: list = []

    if given_name is not None or family_name is not None:
        names = person.get("names", [{}])
        current = names[0] if names else {}
        new_name = {
            "givenName": given_name if given_name is not None else current.get("givenName", ""),
            "familyName": family_name if family_name is not None else current.get("familyName", ""),
        }
        person["names"] = [new_name]
        update_fields.append("names")
    if email is not None:
        person["emailAddresses"] = [{"value": email}]
        update_fields.append("emailAddresses")
    if phone is not None:
        person["phoneNumbers"] = [{"value": phone}]
        update_fields.append("phoneNumbers")
    if organization is not None:
        person["organizations"] = [{"name": organization}]
        update_fields.append("organizations")

    if not update_fields:
        raise ValueError("No fields to update.")

    updated = (
        service.updateContact(resourceName=resource_name, updatePersonFields=",".join(update_fields), body=person)
        .execute()
    )
    return _fmt(updated)


def delete_contact(resource_name: str) -> None:
    """Delete a contact by resource name, e.g. 'people/c1234567890'."""
    _people().deleteContact(resourceName=resource_name).execute()