# MamakBot V2 – Local Food Ordering Chatbot

## 1. Project Information

| Information | Details |
|---|---|
| Project Name | MamakBot V2 |
| Course | CSM5604 – Conversational Artificial Intelligence |
| Assignment | Mini Project 1 |
| University | Universiti Putra Malaysia (UPM) |
| Student Name | Nida Damia Binti Mohd Nizam |
| Matric Number | GS77239 |
| Semester | Semester 1, 2026/2027 |

## 2. Project Overview

MamakBot is a conversational AI chatbot developed using the Rasa
framework to simulate food ordering at a Malaysian mamak restaurant.

The chatbot allows customers to browse the menu, enquire about
prices, place multiple orders, customize food and beverages, and
choose between delivery and self-pickup.

The project aims to replicate realistic Malaysian ordering
conversations involving English, Bahasa Melayu and mixed-language
(Manglish) expressions.

## 3. Project Objectives

- Develop a conversational AI chatbot using the Rasa framework.
- Recognize customer intents and extract relevant entities.
- Support realistic Malaysian food-ordering conversations.
- Manage multiple items using a shopping cart and pending-item queue.
- Handle food and beverage customization.
- Calculate order totals automatically.
- Evaluate chatbot performance using realistic customer scenarios.
- Identify chatbot limitations and propose appropriate improvements.

## 4. Main Functionalities

- Customer greetings and menu display
- Food and beverage price enquiries
- Food and beverage ordering
- Multiple-item ordering
- Quantity recognition
- Food spice-level customization
- Beverage sugar-level customization
- Shopping cart management
- Pending-item queue management
- Item removal and order cancellation
- Order summary and total calculation
- Delivery and self-pickup
- Delivery address collection
- Estimated preparation time
- Simulated order confirmation
- Fallback handling

## 5. Technologies Used

- Python
- Rasa Open Source
- Rasa SDK
- YAML
- JSON
- Natural Language Understanding (NLU)
- DIET Classifier
- Rule Policy
- TED Policy
- Visual Studio Code
- Git and GitHub

## 6. System Architecture

The chatbot processes customer messages through four main components:

1. Natural Language Understanding (NLU)
   - Recognizes the customer's intent.
   - Extracts relevant entities such as menu items and quantities.

2. Dialogue Management
   - Maintains conversation context.
   - Uses stories, rules, slots and forms to determine the next action.

3. Custom Actions
   - Processes customer orders.
   - Manages shopping cart and pending items.
   - Calculates prices and delivery charges.

4. Response Generation
   - Provides appropriate responses, clarification questions,
     order summaries and confirmations.

## 7. Project Structure

```text
ChatBot_Food/
├── actions/
│   ├── __init__.py
│   └── actions.py
├── data/
│   ├── nlu.yml
│   ├── rules.yml
│   └── stories.yml
├── models/
├── config.yml
├── credentials.yml
├── domain.yml
├── endpoints.yml
├── menu.json
├── .gitignore
└── README.md
```

The models directory is generated after training and may be excluded
from the GitHub repository.

## 8. Installation and Setup

### 8.1 Create a Virtual Environment

```powershell
python -m venv .venv
```

### 8.2 Activate the Virtual Environment

For Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 8.3 Install Dependencies

If a requirements.txt file is provided:

```powershell
pip install -r requirements.txt
```

Use the Python, Rasa and Rasa SDK versions compatible with the
original project environment.

### 8.4 Validate the Project

```powershell
rasa data validate
```

### 8.5 Train the Rasa Model

```powershell
rasa train
```

## 9. Running the Chatbot

Two separate terminals are required.

### Terminal 1: Start the Action Server

```powershell
.\.venv\Scripts\Activate.ps1
rasa run actions
```

### Terminal 2: Start Rasa Shell

```powershell
.\.venv\Scripts\Activate.ps1
rasa shell
```

Once the chatbot is running, enter customer messages in Rasa Shell.

To restart a conversation:

```text
/restart
```

## 10. Menu

### Food

| Item | Price (RM) |
|---|---:|
| Nasi Lemak | 4.00 |
| Nasi Lemak Ayam | 8.00 |
| Roti Canai | 1.50 |
| Roti Telur | 3.00 |
| Mee Goreng Mamak | 6.00 |
| Maggi Goreng | 6.50 |
| Nasi Goreng | 5.00 |
| Nasi Goreng Kampung | 7.00 |
| Nasi Goreng Ayam | 8.00 |
| Nasi Kandar Ayam | 9.00 |

### Beverages

| Item | Price (RM) |
|---|---:|
| Teh Tarik | 2.00 |
| Teh Ais | 2.50 |
| Milo Ais | 3.50 |
| Kopi O | 1.80 |
| Sirap Bandung | 3.00 |
| Limau Ais | 2.50 |
| Teh O Ais | 2.00 |
| Air Kosong | 0.50 |

### Delivery Charges

| Order Type | Charge |
|---|---:|
| Delivery | RM3.00 |
| Self-pickup | Free |

## 11. Intents and Sample Customer Prompts

The following table describes the customer requests covered by
MamakBot. The exact intent identifiers are defined in data/nlu.yml
and domain.yml.

| Intent Function | Sample Customer Prompt |
|---|---|
| Greeting | Hi boss |
| Menu request | Can I see your menu? |
| Price enquiry | How much is nasi lemak ayam? |
| Food ordering | I want one nasi lemak |
| Beverage ordering | I would like one Milo Ais |
| Food and beverage ordering | Nasi lemak satu and teh tarik satu |
| Add item | Tambah dua roti canai |
| Provide quantity | Two please |
| Food customization | Make it less spicy |
| Beverage customization | Kurang manis |
| Remove item | Remove Milo Ais |
| Update customization | Change nasi lemak ayam to mild |
| View cart | Can I see my order summary? |
| Finish order | That's all for now |
| Order type | I'll pick up the order myself |
| Provide address | No. 12, Jalan Contoh 3, Taman Demo |
| Confirm order | Yes, please confirm my order |
| Reject or cancel order | Cancel my entire order |

These prompts represent intended functionality. Some natural-language
variations require further testing and improvement.

## 12. Entities

Entities allow the chatbot to extract specific information from
customer messages.

| Entity Information | Example Values |
|---|---|
| Food item | Nasi Lemak Ayam, Roti Canai |
| Beverage item | Milo Ais, Teh Tarik |
| Food quantity | 1, 2, one, dua |
| Beverage quantity | 2, two, satu |
| Spice level | Mild, normal, extra spicy |
| Sugar level | Less sugar, normal, no sugar |
| Order type | Delivery, pickup |
| Delivery address | House number, street and residential area |

## 13. Forms and Conversation Management

### Item Order Form

The item_order_form collects the information required to complete
an individual order item.

Information collected:

- Menu item
- Quantity
- Customization preference

Food customization options:

- No spicy
- Mild
- Normal
- Extra spicy

Beverage customization options:

- No sugar
- Less sugar
- Normal
- Extra sugar

### Checkout Form

The checkout process collects:

- Order type
- Delivery address, if delivery is selected

The chatbot then displays the order summary, calculates the total
and requests customer confirmation.

## 14. Custom Actions

Custom actions implement the business logic of the chatbot.

| Custom Action | Description | Example Trigger |
|---|---|---|
| action_prepare_item | Prepares the current order item | I want nasi lemak |
| action_queue_items | Queues additional items during an active order | Add two roti canai |
| action_add_to_cart | Adds the completed item to the cart | Completing item customization |
| action_process_pending_items | Processes the next queued item | Completing the current item |
| action_update_customization | Updates an eligible existing cart item | Change nasi lemak ayam to mild |

Additional custom action functions handle menu display, price
enquiries, cart removal, order summaries, checkout, confirmation,
cancellation and form validation.

The complete action definitions are available in actions/actions.py
and domain.yml.

## 15. Sample Conversation Scenarios

### Scenario 1: Full English

```text
Hi, can I see your menu?
How much is the nasi lemak ayam?
I'd like one nasi lemak ayam, please.
Make it less spicy.
Can I also get two roti canai?
Normal, please.
I'd like one iced Milo with less sugar.
That's all for now.
I'll pick up the order myself.
Can I see my order summary?
Yes, please confirm my order.
```

### Scenario 2: Full Bahasa Melayu

```text
Assalamualaikum, boleh tengok menu?
Berapa harga nasi goreng ayam?
Saya nak dua nasi goreng ayam.
Kurang pedas.
Tambah satu roti telur.
Biasa sahaja.
Saya nak dua teh tarik kurang manis.
Itu sahaja pesanan saya.
Saya nak penghantaran ke rumah.
Alamat saya No. 12, Jalan Contoh 3, Taman Demo.
Ya, saya nak sahkan pesanan.
```

### Scenario 3: Mixed Language (Manglish)

```text
Boss, menu ada tak?
Nasi lemak ayam berapa?
Okay boss, nasi lemak ayam satu.
Sambal extra pedas ya.
Tambah roti canai dua.
Biasa je boss.
Teh tarik satu, kurang manis.
Milo ais satu also.
Eh, cancel Milo ais tadi.
Ganti dengan limau ais satu.
Less sugar ya.
Okay boss, itu je.
Tapau, nanti saya collect.
Okay confirm.
```

## 16. Functional Testing Results

The chatbot was evaluated using realistic customer ordering
conversations in English, Bahasa Melayu and Manglish.

| Scenario | Result | Observation |
|---|---|---|
| Full English | Pass with minor limitation | Successfully completed and confirmed an RM14.50 pickup order |
| Full Malay | Fail | Customization incorrectly triggered checkout |
| Manglish | Partial functionality | Price enquiry and customization worked, but item cancellation cleared the entire cart |
| Group order | Pending | Requires testing |
| Indecisive customer | Pending | Requires testing |
| Customer with typos | Pending | Requires testing |
| Traditional mamak conversation | Pending | Requires testing |

### Verified English Order Output

| Item | Quantity | Customization | Amount (RM) |
|---|---:|---|---:|
| Nasi Lemak Ayam | 1 | Mild | 8.00 |
| Roti Canai | 2 | Normal | 3.00 |
| Milo Ais | 1 | Less sugar | 3.50 |
| Pickup Fee | | | 0.00 |
| Total | | | 14.50 |

Order type: Self-pickup

Estimated preparation time: 15–20 minutes

Order status: Successfully confirmed

## 17. Current Limitations and Proposed Improvements

| Observed Issue | Proposed Solution |
|---|---|
| Some Malay menu requests trigger fallback | Add more examples to the existing menu intent |
| Natural Malay delivery requests are not recognized | Expand existing order-type training examples |
| "Biasa sahaja" incorrectly triggers checkout | Improve customization intent examples and form handling |
| Quantities appearing after menu names are missed | Improve entity annotations and quantity extraction |
| Cancelling one item clears the entire cart | Distinguish item removal from full-order cancellation and improve custom action logic |
| Repeated order-summary requests display only the cart | Improve summary action routing based on the conversation state |

### Improvement Strategy

When the chatbot encounters an error, the affected component
should be identified before modifying the system.

If an existing customer request is misunderstood, more training
examples should be added to its existing intent.

A new intent should only be introduced when a distinct customer
request is not covered by the existing intents.

If relevant information is extracted incorrectly, entity
annotations, normalization and extraction logic should be improved.

If the intent and entities are correct but the chatbot performs an
incorrect action, the dialogue rules, forms, slots or custom
actions should be reviewed.

## 18. Debugging and Retesting

To inspect intent predictions and extracted entities:

```powershell
rasa shell nlu
```

To inspect dialogue management and action execution:

```powershell
rasa shell --debug
```

After modifying training data or dialogue configurations:

```powershell
rasa data validate
rasa train
```

Restart the action server after modifying custom Python actions.

Retest the original failed conversations and additional unseen
customer expressions to evaluate whether the modifications
improve chatbot behaviour.

## 19. Future Enhancements

- Improve Malay and Manglish language recognition.
- Expand spelling-error and colloquial-language handling.
- Improve multi-item ordering and quantity extraction.
- Improve item-specific cancellation and order modification.
- Strengthen conversation context management.
- Improve delivery address recognition.
- Conduct comprehensive NLU and dialogue evaluation.
- Develop a graphical user interface.
- Integrate persistent order storage.

## 20. Disclaimer

MamakBot is an academic prototype developed for educational
purposes. Order confirmations are simulated. The system does not
process real payments or place actual restaurant orders.

## 21. Author

Nida Damia Binti Mohd Nizam

Matric Number: GS77239

Master of Computer Science (Intelligent Systems)

Universiti Putra Malaysia (UPM)

CSM5604 – Conversational Artificial Intelligence