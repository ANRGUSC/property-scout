// Replay bounded list and sorted multiset policies, one fresh container per row.
#include <algorithm>
#include <functional>
#include <iostream>
#include <iterator>
#include <list>
#include <set>
#include <stdexcept>
#include <string>

using List = std::list<char>;

template <typename Container>
void replay(const std::string& order, const std::string& overflow,
            std::size_t limit, const std::string& events) {
    Container items;
    char taken = 0;
    if (events != "-") {
        for (char event : events) {
            taken = 0;
            if (event == 'T') {
                if (!items.empty()) {
                    taken = *items.begin();
                    items.erase(items.begin());
                }
                continue;
            }
            if (event == 'X') {
                items.clear();
                continue;
            }
            if (event < 'A' || event > 'C')
                throw std::invalid_argument("unknown offer");

            if (order == "refresh") {
                auto old = std::find(items.begin(), items.end(), event);
                if (old != items.end()) items.erase(old);
            }
            if (items.size() == limit) {
                if (overflow == "reject") continue;
                if (overflow == "front") items.erase(items.begin());
                else if (overflow == "back") items.erase(std::prev(items.end()));
                else if (overflow == "reset") items.clear();
                else throw std::invalid_argument("unknown overflow");
            }
            // For multiset this position is only a hint. The comparator
            // determines the actual position, including duplicate keys.
            items.insert(order == "lifo" ? items.begin() : items.end(), event);
        }
    }

    std::cout << "[[";
    bool comma = false;
    for (char key : items) {
        if (comma) std::cout << ',';
        std::cout << '"' << key << '"';
        comma = true;
    }
    std::cout << "],";
    if (taken) std::cout << '"' << taken << '"';
    else std::cout << "null";
    std::cout << "]\n";
}

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    std::string policy, events;
    std::size_t capacity;
    while (std::cin >> policy >> capacity >> events) {
        auto split = policy.find('_');
        auto order = policy.substr(0, split);
        auto overflow = policy.substr(split + 1);
        if (order == "ascending")
            replay<std::multiset<char>>(order, overflow, capacity, events);
        else if (order == "descending")
            replay<std::multiset<char, std::greater<char>>>(order, overflow, capacity, events);
        else if (order == "fifo" || order == "lifo" || order == "refresh")
            replay<List>(order, overflow, capacity, events);
        else throw std::invalid_argument("unknown order");
    }
}
