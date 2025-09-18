import json
import os
from typing import List

class Settings:
    def __init__(self):
        self.config_file = "/data/settings.json"
        self.load()
    
    def load(self):
        if os.path.exists(self.config_file):
            with open(self.config_file, 'r') as f:
                config = json.load(f)
                self.roi_threshold = config.get('roi_threshold', 0.15)
                self.ads_allocation_mode = config.get('ads_allocation_mode', 'revenue_share')
                self.tracking_allocation_mode = config.get('tracking_allocation_mode', 'flat')
                self.gmail_labels = config.get('gmail_labels', [
                    'AMZ-ORDERS',
                    'AMZ-SHIPPED',
                    'AMZ-DELIVERED',
                    'AMZ-CANCELLED'
                ])
        else:
            self.roi_threshold = 0.15
            self.ads_allocation_mode = 'revenue_share'
            self.tracking_allocation_mode = 'flat'
            self.gmail_labels = [
                'AMZ-ORDERS',
                'AMZ-SHIPPED',
                'AMZ-DELIVERED',
                'AMZ-CANCELLED'
            ]
            self.save()
    
    def save(self):
        os.makedirs(os.path.dirname(self.config_file), exist_ok=True)
        with open(self.config_file, 'w') as f:
            json.dump({
                'roi_threshold': self.roi_threshold,
                'ads_allocation_mode': self.ads_allocation_mode,
                'tracking_allocation_mode': self.tracking_allocation_mode,
                'gmail_labels': self.gmail_labels
            }, f, indent=2)

settings = Settings()