"""
Visual Web Scraper using Playwright
Captures screenshots and extracts data from web pages
"""

import asyncio
import base64
import json
import re
from datetime import datetime
from typing import Dict, List, Any, Optional
from playwright.async_api import async_playwright, Page, Browser
from bs4 import BeautifulSoup
from PIL import Image
import io
import logging

logger = logging.getLogger(__name__)

class VisualScraper:
    def __init__(self):
        self.browser: Optional[Browser] = None
        self.context = None
        self.page: Optional[Page] = None
        
    async def initialize(self, headless: bool = True):
        """Initialize Playwright browser"""
        playwright = await async_playwright().start()
        self.browser = await playwright.chromium.launch(
            headless=headless,
            args=['--no-sandbox', '--disable-setuid-sandbox']
        )
        self.context = await self.browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        )
        self.page = await self.context.new_page()
        logger.info("Playwright browser initialized")
        
    async def close(self):
        """Close browser instance"""
        if self.browser:
            await self.browser.close()
            
    async def capture_screenshot(self, url: str, full_page: bool = False) -> bytes:
        """Capture screenshot of a webpage"""
        try:
            await self.page.goto(url, wait_until='networkidle')
            screenshot = await self.page.screenshot(full_page=full_page)
            logger.info(f"Screenshot captured for {url}")
            return screenshot
        except Exception as e:
            logger.error(f"Failed to capture screenshot: {str(e)}")
            raise
            
    async def extract_text_from_page(self, url: str) -> str:
        """Extract all visible text from a webpage"""
        try:
            await self.page.goto(url, wait_until='networkidle')
            text = await self.page.inner_text('body')
            return text
        except Exception as e:
            logger.error(f"Failed to extract text: {str(e)}")
            return ""
            
    async def scrape_amazon_order_page(self, url: str) -> Dict[str, Any]:
        """Scrape Amazon order page for order details"""
        try:
            await self.page.goto(url, wait_until='networkidle')
            
            # Take screenshot for visual record
            screenshot = await self.page.screenshot(full_page=True)
            
            # Extract order details
            order_data = {}
            
            # Try to extract order number
            order_number_element = await self.page.query_selector('[data-test="order-number"]')
            if not order_number_element:
                order_number_element = await self.page.query_selector('span:has-text("Order #")')
            
            if order_number_element:
                order_data['order_id'] = await order_number_element.inner_text()
                order_data['order_id'] = re.search(r'\d{3}-\d{7}-\d{7}', order_data['order_id'])
                if order_data['order_id']:
                    order_data['order_id'] = order_data['order_id'].group()
            
            # Extract items
            items = []
            item_elements = await self.page.query_selector_all('.shipment-item, .a-box.item')
            
            for item in item_elements:
                item_data = {}
                
                # Product name
                title = await item.query_selector('.a-link-normal, .item-title')
                if title:
                    item_data['product'] = await title.inner_text()
                
                # Quantity
                qty = await item.query_selector('.item-quantity, span:has-text("Qty:")')
                if qty:
                    qty_text = await qty.inner_text()
                    qty_match = re.search(r'\d+', qty_text)
                    if qty_match:
                        item_data['qty'] = int(qty_match.group())
                
                # Price
                price = await item.query_selector('.a-color-price, .item-price')
                if price:
                    price_text = await price.inner_text()
                    price_match = re.search(r'[\d,]+\.?\d*', price_text)
                    if price_match:
                        item_data['price'] = float(price_match.group().replace(',', ''))
                
                items.append(item_data)
            
            order_data['items'] = items
            
            # Extract shipping address
            address_element = await self.page.query_selector('.shipment-address, .delivery-address')
            if address_element:
                address_text = await address_element.inner_text()
                order_data['shipping_address'] = address_text
                
                # Parse city and state
                city_state_match = re.search(r'([^,]+),\s*([A-Z]{2})', address_text)
                if city_state_match:
                    order_data['city'] = city_state_match.group(1).strip()
                    order_data['state'] = city_state_match.group(2).strip()
            
            # Extract order status
            status_element = await self.page.query_selector('.shipment-status, .delivery-status')
            if status_element:
                order_data['status'] = await status_element.inner_text()
            
            # Save screenshot
            order_data['screenshot'] = base64.b64encode(screenshot).decode('utf-8')
            
            return order_data
            
        except Exception as e:
            logger.error(f"Failed to scrape Amazon page: {str(e)}")
            return {}
    
    async def scrape_tiktok_order_page(self, url: str) -> Dict[str, Any]:
        """Scrape TikTok seller center order page"""
        try:
            await self.page.goto(url, wait_until='networkidle')
            
            # Wait for order details to load
            await self.page.wait_for_selector('.order-detail', timeout=10000)
            
            order_data = {}
            
            # Extract order ID
            order_id = await self.page.query_selector('.order-id, [data-testid="order-id"]')
            if order_id:
                order_data['order_id'] = await order_id.inner_text()
            
            # Extract customer info
            customer_name = await self.page.query_selector('.customer-name')
            if customer_name:
                order_data['customer_name'] = await customer_name.inner_text()
            
            # Extract items
            items = []
            item_rows = await self.page.query_selector_all('.product-row, .order-item')
            
            for item in item_rows:
                item_data = {}
                
                # Product name
                product_name = await item.query_selector('.product-name')
                if product_name:
                    item_data['product'] = await product_name.inner_text()
                
                # SKU
                sku = await item.query_selector('.product-sku')
                if sku:
                    item_data['sku'] = await sku.inner_text()
                
                # Quantity
                qty = await item.query_selector('.product-qty')
                if qty:
                    item_data['qty'] = int(await qty.inner_text())
                
                # Price
                price = await item.query_selector('.product-price')
                if price:
                    price_text = await price.inner_text()
                    price_match = re.search(r'[\d,]+\.?\d*', price_text)
                    if price_match:
                        item_data['price'] = float(price_match.group().replace(',', ''))
                
                items.append(item_data)
            
            order_data['items'] = items
            
            # Take screenshot
            screenshot = await self.page.screenshot(full_page=True)
            order_data['screenshot'] = base64.b64encode(screenshot).decode('utf-8')
            
            return order_data
            
        except Exception as e:
            logger.error(f"Failed to scrape TikTok page: {str(e)}")
            return {}
    
    async def monitor_page_for_data(self, url: str, selectors: Dict[str, str], timeout: int = 30000) -> Dict[str, Any]:
        """
        Monitor a page and extract data based on CSS selectors
        
        Args:
            url: Page URL to monitor
            selectors: Dictionary of field names to CSS selectors
            timeout: Maximum time to wait for elements
            
        Returns:
            Dictionary of extracted data
        """
        try:
            await self.page.goto(url, wait_until='networkidle')
            
            extracted_data = {}
            
            for field_name, selector in selectors.items():
                try:
                    # Wait for element to appear
                    await self.page.wait_for_selector(selector, timeout=timeout)
                    
                    # Extract text
                    element = await self.page.query_selector(selector)
                    if element:
                        text = await element.inner_text()
                        extracted_data[field_name] = text.strip()
                        
                except Exception as e:
                    logger.warning(f"Could not extract {field_name}: {str(e)}")
                    extracted_data[field_name] = None
            
            # Take screenshot for verification
            screenshot = await self.page.screenshot(full_page=False)
            extracted_data['screenshot_timestamp'] = datetime.now().isoformat()
            extracted_data['screenshot'] = base64.b64encode(screenshot).decode('utf-8')
            
            return extracted_data
            
        except Exception as e:
            logger.error(f"Failed to monitor page: {str(e)}")
            return {}
    
    async def fill_form_and_submit(self, url: str, form_data: Dict[str, str], submit_selector: str):
        """
        Fill out a form on a webpage and submit it
        
        Args:
            url: Page URL with the form
            form_data: Dictionary of field selectors to values
            submit_selector: CSS selector for submit button
        """
        try:
            await self.page.goto(url, wait_until='networkidle')
            
            # Fill form fields
            for selector, value in form_data.items():
                await self.page.fill(selector, value)
                await asyncio.sleep(0.5)  # Small delay between fields
            
            # Click submit
            await self.page.click(submit_selector)
            
            # Wait for navigation or response
            await self.page.wait_for_load_state('networkidle')
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to fill form: {str(e)}")
            return False
    
    async def extract_table_data(self, url: str, table_selector: str = 'table') -> List[Dict[str, Any]]:
        """Extract data from HTML tables"""
        try:
            await self.page.goto(url, wait_until='networkidle')
            
            # Get table HTML
            table_element = await self.page.query_selector(table_selector)
            if not table_element:
                return []
            
            table_html = await table_element.inner_html()
            
            # Parse with BeautifulSoup
            soup = BeautifulSoup(table_html, 'html.parser')
            
            # Extract headers
            headers = []
            header_row = soup.find('tr')
            if header_row:
                headers = [th.get_text(strip=True) for th in header_row.find_all(['th', 'td'])]
            
            # Extract data rows
            data = []
            for row in soup.find_all('tr')[1:]:  # Skip header row
                cells = row.find_all(['td', 'th'])
                if cells:
                    row_data = {}
                    for i, cell in enumerate(cells):
                        if i < len(headers):
                            row_data[headers[i]] = cell.get_text(strip=True)
                    data.append(row_data)
            
            return data
            
        except Exception as e:
            logger.error(f"Failed to extract table data: {str(e)}")
            return []

    async def wait_and_click(self, selector: str, timeout: int = 30000) -> bool:
        """Wait for element and click it"""
        try:
            await self.page.wait_for_selector(selector, timeout=timeout)
            await self.page.click(selector)
            return True
        except Exception as e:
            logger.error(f"Failed to click element {selector}: {str(e)}")
            return False
    
    async def scroll_to_load_all(self, pause: float = 1.0):
        """Scroll page to load all lazy-loaded content"""
        try:
            # Get initial height
            last_height = await self.page.evaluate('document.body.scrollHeight')
            
            while True:
                # Scroll to bottom
                await self.page.evaluate('window.scrollTo(0, document.body.scrollHeight)')
                
                # Wait for new content to load
                await asyncio.sleep(pause)
                
                # Check if new content loaded
                new_height = await self.page.evaluate('document.body.scrollHeight')
                if new_height == last_height:
                    break
                last_height = new_height
                
        except Exception as e:
            logger.error(f"Failed to scroll page: {str(e)}")

# Async context manager for easy usage
class VisualScraperContext:
    def __init__(self, headless: bool = True):
        self.scraper = VisualScraper()
        self.headless = headless
        
    async def __aenter__(self):
        await self.scraper.initialize(self.headless)
        return self.scraper
        
    async def __aexport__(self, exc_type, exc_val, exc_tb):
        await self.scraper.close()