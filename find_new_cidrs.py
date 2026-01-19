import ipaddress
import subprocess
import re
import sys

def load_ips(filename):
    ips = []
    try:
        with open(filename, 'r') as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        ips.append(ipaddress.ip_address(line))
                    except ValueError:
                        pass
    except FileNotFoundError:
        pass
    return ips

def load_cidrs(filename):
    cidrs = []
    try:
        with open(filename, 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'):
                    try:
                        cidrs.append(ipaddress.ip_network(line, strict=False))
                    except ValueError:
                        pass
    except FileNotFoundError:
        pass
    return cidrs

def get_missing_ips(ips, cidrs):
    missing = []
    for ip in ips:
        found = False
        for network in cidrs:
            if ip in network:
                found = True
                break
        if not found:
            missing.append(ip)
    return missing

def get_cidr_from_whois(ip_obj):
    ip_str = str(ip_obj)
    try:
        # Run whois command
        result = subprocess.run(['whois', ip_str], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10)
        output = result.stdout
    except Exception as e:
        print(f"Error running whois for {ip_str}: {e}", file=sys.stderr)
        return None

    # Strategies to find CIDR
    
    # 1. Look for explicit CIDR or route fields
    # Pattern: "CIDR: x.x.x.x/y" or "route: x.x.x.x/y" or "route6: ..."
    cidr_pattern = re.compile(r'(?:CIDR|route|route6):\s*([0-9a-fA-F.:]+/[0-9]+)', re.IGNORECASE)
    matches = cidr_pattern.findall(output)
    
    valid_networks = []
    for m in matches:
        try:
            # Clean up potentially multiple items on one line or trailing comments
            # Although the regex above captures just the CIDR part usually.
            net_str = m.strip()
            net = ipaddress.ip_network(net_str, strict=False)
            if ip_obj in net:
                valid_networks.append(net)
        except ValueError:
            continue
            
    if valid_networks:
        # Return the most specific one (max prefix length)
        valid_networks.sort(key=lambda n: n.prefixlen, reverse=True)
        return valid_networks[0]

    # 2. Look for NetRange or inetnum
    # NetRange:       149.102.247.0 - 149.102.247.255
    # inetnum:        154.47.29.0 - 154.47.29.255
    range_pattern = re.compile(r'(?:NetRange|inetnum):\s*([0-9a-fA-F.:]+)\s*-\s*([0-9a-fA-F.:]+)', re.IGNORECASE)
    range_matches = range_pattern.findall(output)
    
    valid_ranges = []
    for start_str, end_str in range_matches:
        try:
            start_ip = ipaddress.ip_address(start_str.strip())
            end_ip = ipaddress.ip_address(end_str.strip())
            
            # Check if our IP is in this range
            if start_ip <= ip_obj <= end_ip:
                # Convert range to CIDRs (might be multiple, we take the set)
                # summarize_address_range returns an iterator of networks
                networks = list(ipaddress.summarize_address_range(start_ip, end_ip))
                # For simplicity, if it returns multiple, we might just return them all or the one containing the IP?
                # Usually we want the aggregate that covers the range. 
                # If the range is not a perfect CIDR, summarize returns multiple.
                # Let's just verify which one contains the IP and add it.
                for net in networks:
                     if ip_obj in net:
                         valid_ranges.append(net)
        except ValueError:
            continue

    if valid_ranges:
        # Most specific
        valid_ranges.sort(key=lambda n: n.prefixlen, reverse=True)
        return valid_ranges[0]

    return None

def main():
    print("Loading data...")
    ips = load_ips('hr.ips')
    cidrs = load_cidrs('hr.zone')
    
    print(f"Checking {len(ips)} IPs against {len(cidrs)} CIDRs...")
    missing_ips = get_missing_ips(ips, cidrs)
    
    if not missing_ips:
        print("No missing IPs found.")
        return

    print(f"Found {len(missing_ips)} IPs not in hr.zone.")
    
    # Use a set to store unique IPs to query to avoid duplicate whois calls
    unique_missing_ips = sorted(list(set(missing_ips)))
    
    new_cidrs = set()
    
    for i, ip in enumerate(unique_missing_ips):
        print(f"[{i+1}/{len(unique_missing_ips)}] Querying whois for {ip}...", end=' ', flush=True)
        cidr = get_cidr_from_whois(ip)
        if cidr:
            print(f"Found: {cidr}")
            new_cidrs.add(cidr)
        else:
            print("No CIDR found.")

    if new_cidrs:
        output_file = 'hr.zone.additional'
        print(f"\nWriting {len(new_cidrs)} new CIDRs to {output_file}...")
        with open(output_file, 'w') as f:
            for cidr in sorted(new_cidrs):
                f.write(str(cidr) + '\n')
        print("Done.")
    else:
        print("No new CIDRs could be determined.")

if __name__ == "__main__":
    main()
