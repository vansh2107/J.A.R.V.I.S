import uiautomation as auto
import logging
from typing import List, Dict, Any, Optional

class AccessibilityScanner:
    """
    Uses Windows UI Automation (UIA) to inspect the desktop's accessibility tree.
    Faster and more precise than raw computer vision for structured apps.
    """
    
    @staticmethod
    def get_element_at_cursor() -> Optional[Dict[str, Any]]:
        """Returns details about the UI element currently under the mouse."""
        try:
            element = auto.ControlFromCursor()
            if not element:
                return None
            
            return {
                "name": element.Name,
                "type": element.ControlTypeName,
                "id": element.AutomationId,
                "rect": (element.BoundingRectangle.left, element.BoundingRectangle.top, 
                         element.BoundingRectangle.right, element.BoundingRectangle.bottom),
                "handle": element.NativeWindowHandle,
                "description": element.Description
            }
        except Exception as e:
            logging.debug(f"Accessibility: Error getting element at cursor: {e}")
            return None

    @staticmethod
    def find_elements_by_name(name: str, root: Optional[auto.Control] = None) -> List[Dict[str, Any]]:
        """Finds all elements matching a name in the UI tree."""
        try:
            target = root or auto.GetRootControl()
            if not target:
                return []
                
            # Ensure target has FindAll (some controls like PaneControl might be limited)
            if not hasattr(target, "FindAll"):
                try:
                    top = target.GetTopLevelControl()
                    if top and hasattr(top, "FindAll"):
                        target = top
                except:
                    pass
            
            if not hasattr(target, "FindAll"):
                return []

            results = []
            for element in target.FindAll(searchDepth=0xFF, Name=name):
                try:
                    results.append({
                        "name": element.Name,
                        "type": element.ControlTypeName,
                        "rect": (element.BoundingRectangle.left, element.BoundingRectangle.top, 
                                 element.BoundingRectangle.right, element.BoundingRectangle.bottom)
                    })
                except:
                    continue
            return results
        except Exception as e:
            logging.debug(f"Accessibility: Find error: {e}")
            return []

    @staticmethod
    def get_active_window_tree() -> List[Dict[str, Any]]:
        """Returns a simplified list of interactive elements in the active window."""
        try:
            window = auto.GetForegroundControl()
            if not window:
                return []
            
            # Ensure we have a control that supports FindAll (PaneControl sometimes lacks it)
            if not hasattr(window, "FindAll"):
                try:
                    top = window.GetTopLevelControl()
                    if top and hasattr(top, "FindAll"):
                        window = top
                except:
                    pass
            
            if not hasattr(window, "FindAll"):
                # Last resort: try GetChildren if FindAll is missing
                try:
                    children = window.GetChildren()
                    elements = []
                    for element in children:
                        if element.Name and element.ControlTypeName in ["ButtonControl", "TabItemControl", "MenuItemControl", "HyperlinkControl"]:
                            elements.append({
                                "name": element.Name,
                                "type": element.ControlTypeName,
                                "rect": (element.BoundingRectangle.left, element.BoundingRectangle.top, 
                                         element.BoundingRectangle.right, element.BoundingRectangle.bottom)
                            })
                    return elements
                except:
                    return []
            
            elements = []
            # Find buttons, tabs, menu items, etc.
            for element in window.FindAll(searchDepth=3): # Reasonable depth
                try:
                    if element.Name and element.ControlTypeName in ["ButtonControl", "TabItemControl", "MenuItemControl", "HyperlinkControl"]:
                        elements.append({
                            "name": element.Name,
                            "type": element.ControlTypeName,
                            "rect": (element.BoundingRectangle.left, element.BoundingRectangle.top, 
                                     element.BoundingRectangle.right, element.BoundingRectangle.bottom)
                        })
                except:
                    continue
            return elements
        except Exception as e:
            # Use debug level for repetitive tree errors to avoid log spam if it continues
            logging.debug(f"Accessibility: Active window tree error: {e}")
            return []
