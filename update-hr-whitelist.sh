#!/bin/bash

# Configuration
SET_NAME="croatia_whitelist"
# Absolute path to the directory containing your zone files
ZONE_DIR="/home/dpavlin/hr-ips"
HR_ZONE_URL="http://www.ipdeny.com/ipblocks/data/countries/hr.zone"
FILES="$ZONE_DIR/hr.zone $ZONE_DIR/hr.zone.additional"

# Check for root privileges
if [ "$EUID" -ne 0 ]; then
    echo "Error: This script must be run as root to modify ipsets."
    exit 1
fi

# Check if ipset is installed
if ! command -v ipset &> /dev/null; then
    echo "Error: 'ipset' command not found. Please install it."
    exit 1
fi

# Download latest hr.zone
echo "Downloading latest hr.zone from $HR_ZONE_URL..."
wget -qO "$ZONE_DIR/hr.zone" "$HR_ZONE_URL"
if [ $? -ne 0 ]; then
    echo "Warning: Failed to download hr.zone. Using existing local copy if available."
else
    echo "Download successful."
fi

echo "Updating ipset '$SET_NAME' from files: $FILES"

# Generate ipset restore input
# 1. Create the set if not exists
# 2. Flush it
# 3. Add all unique IPs/CIDRs from the files
{
    echo "create $SET_NAME hash:net -exist"
    echo "flush $SET_NAME"
    
    cat $FILES 2>/dev/null | \
    sed 's/#.*//g' | \
    grep -v '^[[:space:]]*$' | \
    sort -u | \
    while read -r subnet; do
        echo "add $SET_NAME $subnet -exist"
    done

} | ipset restore

if [ $? -eq 0 ]; then
    echo "Successfully updated '$SET_NAME'."
    # List first few entries to verify
    echo "First 5 entries:"
    ipset list $SET_NAME | grep -vE 'Name:|Type:|Revision:|Header:|Size_in_memory:|References:|Members:' | head -n 5
else
    echo "Failed to update ipset."
    exit 1
fi
