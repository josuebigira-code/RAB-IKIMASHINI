# RAB Farm Machinery Registration and Rental System

Project description by Josie

## The problem

The Rwanda Agriculture and Animal Resources Development Board (RAB) does not know who owns the machines (vehicles) that cultivate land, where they are, or whether they are working. Farmers who need a machine also have no easy way to find one nearby, check its price or book it.

## The solution

A nationwide web application where every owner of a land-cultivating machine registers. Each machine is shown by its live location, so a person can open the app on a phone, turn on GPS, see the available machines nearby, compare prices and book one online. This avoids ordering a machine from far away, such as another district. RAB sees all machines and owners, and owners manage their own machines.

## Objectives

- Give RAB a national register of machine owners and their machines.
- Show the location of machines, using GPS.
- Help people find and rent machines near them.
- Show availability and prices per day and per week.
- Allow online booking for a specific time.
- Show RAB and owners which machines are working and which have problems.
## Users and what they can do

|User|Main actions|
|---|---|
|Customer (farmer or cooperative)|Share location, see nearby machines and prices, book, pay, track booking status, rate the service|
|Machine owner|Register, add machines, set prices, accept or reject bookings, report faults, see booking history|
|RAB officer|Verify owners and machines, view the national map, follow machine condition, contact owners, produce reports|
|System administrator|Manage accounts, roles and settings|

## Main features

### Registration and verification

An owner registers with name, phone number, national ID, district, sector and cell. For each machine the owner adds the type (tractor, power tiller and so on), plate or serial number, attachments, photos and prices. RAB checks the details before the machine appears to customers.

### Live location

- **GPS device on the machine (preferred):** a tracker sends the machine's position to the system every few minutes, even when the owner is not using the app.
- **Operator's phone:** the owner or driver shares location from a phone. This is cheaper for a first version, but a web page only sends location reliably while it is open.
Each position is stored with its time, so users can see how recent it is.

### Finding nearby machines

The customer allows the app to use their GPS. The system measures the distance to each available machine and lists the closest first, on a map and in a list. Filters include distance, district, machine type, price and date. If someone has no GPS, they can choose their district and sector.

### Prices and booking

1. The customer chooses a machine and sees its price per day and per week.
2. The customer picks the start date, time and length of rental, and marks where the land is.
3. The system checks that the machine is free for that period, so it cannot be booked twice.
4. The owner accepts or rejects the request.
5. The customer pays online, for example by mobile money, or as agreed with the owner.
6. After the work, the owner marks the booking complete and the customer can rate it.
Booking statuses: pending, accepted, rejected, in progress, completed, cancelled.

### Machine condition

Each machine is marked as **available, booked, working, malfunctioning** or **under repair**. Owners report faults with a short description and date. A faulty machine is hidden from booking, and RAB is notified.

### Dashboards

- **RAB:** map of all machines, totals by district, working and faulty machines, owner list, booking activity and downloadable reports.
- **Owner:** machines, prices, booking requests, income, fault reports and messages from RAB.
### Estimating cultivated land

RAB staff in charge of agriculture mechanisation can see an estimate of the land cultivated by each machine, by district, season or year.

The operator presses **Start work** and **Stop work**, so travel on roads is not counted. While work is on, GPS records the position every few seconds. The system then calculates:

**Area in hectares = implement width in metres × distance worked in metres ÷ 10,000**

For example, a 2 m implement that works along 5,000 m covers about 1 hectare.

Overlapping passes and GPS errors affect the result, so it is an estimate. RAB can compare it with the plot size given in the booking, and test it on measured fields.

The database needs each machine's implement width and a **WorkSession** table: machine, booking, start time, end time, distance and estimated area. Location records link to their work session. This feature fits development stage 3 or later.

## How it will be built

|Part|Technology|
|---|---|
|Backend and logins|Django, with separate roles for customers, owners and RAB|
|Pages|HTML, CSS and Bootstrap, designed for phones first|
|Data for GPS devices and apps|Django REST Framework API|
|Maps|Leaflet with OpenStreetMap (uses a little JavaScript)|
|User location|Browser Geolocation API (requires HTTPS when online)|
|Database|SQLite while learning, PostgreSQL with PostGIS later|
|Payments and messages|Mobile money API and SMS API, added after booking works|

### Main database tables

- **User:** name, phone, role
- **Owner:** user, national ID, location, verification status
- **Machine:** owner, type, plate or serial number, prices, status, verification status
- **Location:** machine, latitude, longitude, time
- **Booking:** customer, machine, start, end, land location, total price, status
- **Payment:** booking, amount, method, status
- **FaultReport:** machine, description, date reported, date fixed
## Development stages

1. Accounts, owner and machine registration, RAB verification.
2. Machine list, prices, search by district and booking.
3. Maps, live location from phones and nearby search.
4. Fault reporting, dashboards and reports.
5. Online payment, SMS notices and real GPS devices.
Stages 1 to 3 make a good first version to demonstrate. You can test location with simulated GPS data before buying any device.

## Challenges and how to handle them

|Challenge|Response|
|---|---|
|GPS devices cost money|Start with phone location, then add trackers|
|Weak internet in some rural areas|Light pages, and SMS for booking notices|
|Some users have no smartphone|A sector agronomist or cooperative books for them|
|False registrations|RAB verifies before a machine is listed|
|Privacy of owners and users|Get consent, limit who sees personal details, protect national IDs|

## Expected benefits

RAB gets reliable information for planning. Farmers find machines sooner and spend less on bringing them from far away. Owners get more customers and fewer idle days.
